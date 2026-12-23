"""PolyCite: a reference manager that runs on your own computer. Local web server + desktop window."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
import zipfile
from typing import Dict, List

from flask import Flask, Response, abort, jsonify, request, send_file, send_from_directory
from werkzeug.exceptions import HTTPException

from . import __version__
from . import docx as wordfmt
from . import dupes, formats, lookup, online, pdfmeta, summary, wordaddin
from .store import TYPES, Library, fold, year_of  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
app = Flask(__name__, static_folder=os.path.join(HERE, "static"))
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024
LIB: Library = None  # type: ignore
NATIVE = {"on": False}
# Windows: a quiet background helper keeps the library and the Word add-in running; the window is a separate process.
MODE = {"bg": False}
WINDOW = {"ready": False, "pid": 0, "seen": 0.0, "focus": False, "close": False, "spawned": 0.0}
WORD = {}  # scanned Word documents waiting to be formatted: token -> {name, data, scan}
_styles_zip = None
_locales_zip = None


def lib() -> Library:
    global LIB
    if LIB is None:
        LIB = Library(os.environ.get("POLYCITE_LIBRARY"))
    return LIB


def err(msg, code=400):
    return jsonify(error=msg), code


def downloads_dir() -> str:
    """The user's Downloads folder (on Windows also when it was moved, e.g. to OneDrive)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
            g = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
                path = p.value
                ctypes.windll.ole32.CoTaskMemFree(p)
                if path and os.path.isdir(path):
                    return path
        except Exception:  # noqa: BLE001
            pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


OWN_FILES: Dict[str, float] = {}  # files PolyCite wrote itself (never auto-imported): name -> time
OWN_PATHS: set = set()  # full paths of the files PolyCite saved in Downloads since it started (these may be opened)
# file types that run as programs when opened: PolyCite never opens these itself
RUNNABLE = (".exe", ".bat", ".cmd", ".com", ".scr", ".pif", ".msi", ".msp", ".lnk", ".js", ".jse", ".vbs", ".vbe",
            ".wsf", ".wsh", ".ps1", ".psm1", ".hta", ".cpl", ".jar", ".reg", ".app", ".command", ".sh", ".py", ".pyw",
            ".scpt", ".workflow", ".action", ".pkg", ".dmg", ".desktop", ".url", ".inf", ".application", ".appref-ms")
TEXT_SAVE_EXT = (".txt", ".ris", ".bib", ".json", ".csv", ".xml", ".md", ".enw", ".nbib")


def body() -> Dict:
    """The JSON object sent with a request; anything else is answered with a clear error instead of a crash."""
    j = request.get_json(force=True, silent=True)
    if not isinstance(j, dict):
        abort(Response(json.dumps({"error": "The request could not be read (a JSON object was expected)."}), 400,
                       mimetype="application/json"))
    if "ids" in j and not (isinstance(j["ids"], list) and all(isinstance(i, int) and not isinstance(i, bool)
                                                           for i in j["ids"])):
        abort(Response(json.dumps({"error": "The request could not be read (ids must be a list of numbers)."}), 400,
                       mimetype="application/json"))
    return j


def inside(path: str, folder: str) -> bool:
    """True when path really lies inside folder (after resolving links and '..'); 'Downloads2' is not inside
    'Downloads'."""
    try:
        a, b = os.path.realpath(path), os.path.realpath(folder)
        return os.path.commonpath([a, b]) == b and a != b
    except (ValueError, OSError):
        return False


def downloads_path(name: str) -> str:
    folder = downloads_dir()
    os.makedirs(folder, exist_ok=True)
    name = re.sub(r'[\\/:*?"<>|]+', "_", name) or "file"
    base, ext = os.path.splitext(name)
    path, i = os.path.join(folder, name), 1
    while os.path.exists(path):
        i += 1
        path = os.path.join(folder, f"{base}-{i}{ext}")
    OWN_FILES[os.path.basename(path)] = time.time()
    OWN_PATHS.add(os.path.realpath(path))
    return path


def deliver(data: bytes, name: str, mime: str):
    """Native window: save into Downloads and report the path. Browser: normal download."""
    OWN_FILES[name] = time.time()  # a browser may save it as name, name (1), ...
    if NATIVE["on"] or request.args.get("save") == "1":
        p = downloads_path(name)
        with open(p, "wb") as f:
            f.write(data)
        return jsonify(path=p)
    return send_file(io.BytesIO(data), as_attachment=True, download_name=name, mimetype=mime)


def open_path(p: str):
    if os.path.splitext(p)[1].lower() in RUNNABLE:
        raise ValueError("this type of file runs as a program; open it yourself from its folder if you trust it")
    if sys.platform == "win32":
        os.startfile(p)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


# ====================================================================== safety
_LOCAL_HOST = re.compile(r"^(127\.0\.0\.1|localhost)(:\d+)?$")
TOKEN_HEADER = "X-PolyCite-Token"
TOKEN_COOKIE = "polycite_t"
_token = {"v": ""}


def _token_file() -> str:
    return os.path.join(os.path.dirname(wordaddin.config_dir()), "session.key")


def session_token() -> str:
    """A secret known only to PolyCite's own pages on this computer. Every request to /api/ must carry it, so a
    web page open in a browser, or a page of another program, cannot read or change the library. The secret is
    kept (readable by this user only) so that a Word panel left open keeps working when PolyCite restarts."""
    if _token["v"]:
        return _token["v"]
    path = _token_file()
    try:
        with open(path, encoding="utf-8") as fh:
            t = fh.read().strip()
        if re.fullmatch(r"[A-Za-z0-9_\-]{32,}", t):
            _token["v"] = t
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(32)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(t)
    except OSError:
        pass  # no place to keep it: the secret then lasts until PolyCite closes
    _token["v"] = t
    return t


def _same_origin(o: str) -> bool:
    """An Origin header that names this very server (same scheme, host and port)."""
    m = re.match(r"^https?://([^/]+)$", o or "")
    return bool(m) and m.group(1).lower() == (request.host or "").lower()


@app.before_request
def _only_local():
    """Answer only requests addressed to this computer (blocks DNS rebinding) and, for everything under /api/,
    only requests that come from PolyCite's own pages: they carry the session secret, which other websites and
    other programs' pages cannot know. Changes must carry it in a header, which a web form cannot send."""
    if not _LOCAL_HOST.match(request.host or ""):
        return err("Forbidden.", 403)
    if not request.path.startswith("/api/"):
        return None
    read_only = request.method in ("GET", "HEAD", "OPTIONS")
    site = request.headers.get("Sec-Fetch-Site")
    if site and site not in ("same-origin", "none") and not (read_only and site == "same-site"):
        return err("Forbidden.", 403)
    o = request.headers.get("Origin")
    if not read_only and o is not None and not _same_origin(o):
        return err("Forbidden.", 403)
    given = request.headers.get(TOKEN_HEADER, "")
    if read_only and not given:  # links, images and the PDF reader cannot add a header to what they load
        given = request.args.get("t", "") or request.cookies.get(TOKEN_COOKIE, "")
    if not given or not secrets.compare_digest(given.encode("utf-8", "replace"), session_token().encode()):
        return err("This window is out of date or is not a PolyCite window. Close it and open it again from PolyCite.",
                   403)
    return None


@app.after_request
def _headers(r):
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.path.startswith("/api/"):
        r.headers.setdefault("Cache-Control", "no-store")
        r.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    return r


@app.errorhandler(Exception)
def _any_error(e):
    """Problems are answered in the form the pages understand ({"error": ...}), never as an HTML error page."""
    if isinstance(e, HTTPException):
        if e.response is not None:
            return e.response
        if request.path.startswith("/api/"):
            msg = {404: "Not found.", 405: "This action is not available.", 413: "The file is too large."}.get(
                e.code, e.description or "The request could not be handled.")
            return jsonify(error=msg), e.code or 500
        return e
    if not request.path.startswith("/api/"):
        raise e
    if isinstance(e, (TypeError, ValueError, KeyError, AttributeError, IndexError)):
        return jsonify(error=f"The request could not be handled: its contents are not what PolyCite expects "
                             f"({type(e).__name__})."), 400
    return jsonify(error=f"PolyCite ran into a problem ({type(e).__name__}: {str(e)[:200]})."), 500


def _page(folder: str, name: str):
    """One of PolyCite's own HTML pages, with the session secret built in: every request the page makes to
    /api/ then carries it automatically."""
    path = os.path.realpath(os.path.join(folder, name))
    if not inside(path, folder) or not os.path.isfile(path):
        abort(404)
    with open(path, encoding="utf-8") as fh:
        htm = fh.read()
    t = session_token()
    boot = ('<script>(function(){var T="' + t + '",f=window.fetch.bind(window);window.POLYCITE_TOKEN=T;'
            'window.fetch=function(u,o){try{var url=new URL(typeof u==="string"?u:u.url,location.href);'
            'if(url.origin===location.origin&&url.pathname.indexOf("/api/")===0){o=Object.assign({},o||{});'
            'var h=new Headers(o.headers||(typeof u!=="string"&&u.headers)||{});h.set("' + TOKEN_HEADER + '",T);'
            'o.headers=h}}catch(e){}return f(u,o)}})();</script>')
    if "<head>" in htm:
        htm = htm.replace("<head>", "<head>" + boot, 1)
    else:
        htm = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + boot, htm, count=1) if "<head" in htm else boot + htm
    r = Response(htm, mimetype="text/html")
    r.headers["Cache-Control"] = "no-store"
    r.set_cookie(TOKEN_COOKIE, t, httponly=True, samesite="Strict", secure=request.is_secure)
    return r


# ====================================================================== pages
@app.get("/")
def index():
    r = _page(app.static_folder, "index.html")
    r.headers["X-Frame-Options"] = "DENY"  # the library window is never shown inside another page
    return r


@app.get("/vendor/<path:name>")
def vendor(name):
    r = send_from_directory(os.path.join(app.static_folder, "vendor"), name)
    if name.endswith(".mjs"):
        r.mimetype = "text/javascript"
    return r


@app.post("/api/updates")
def update_service():
    """Local channel settings stay outside imported library backups."""
    from . import updates
    import urllib.error
    from pathlib import Path
    opts = body()
    pref = Path(_token_file()).with_name("release-channel.txt")
    try:
        repo = updates.REPOSITORY or (pref.read_text(encoding="utf8").strip() if pref.exists() else "")
        if "configure" in opts:
            if updates.REPOSITORY:
                return err("This release channel was set by the publisher.")
            repo = str(opts["configure"]).strip()
            if repo and not updates.valid_repo(repo):
                return err("Enter the publisher's GitHub owner/repository, without a URL.")
            pref.parent.mkdir(parents=True, exist_ok=True)
            pref.write_text(repo, encoding="utf8")
        if "download" in opts:
            folder = downloads_dir()
            os.makedirs(folder, exist_ok=True)
            path = updates.download(opts["download"], folder, repo)
            try:
                if sys.platform == "win32":
                    os.startfile(os.path.dirname(path))
                elif sys.platform == "darwin":
                    subprocess.Popen(["/usr/bin/open", "-R", path])
            except OSError:
                pass
            return jsonify(path=path)
        settings = dict(repo=repo, locked=bool(updates.REPOSITORY))
        if opts.get("settings"):
            return jsonify(settings)
        return jsonify(**updates.check(repo), **settings)
    except urllib.error.HTTPError as e:
        return err("No public release found. Check the repository." if e.code == 404 else
                   f"Update service unavailable (HTTP {e.code}). Try later.")
    except (OSError, subprocess.SubprocessError):
        return err("Update unavailable. Check your connection, Downloads folder and free space.")
    except (KeyError, TypeError, json.JSONDecodeError):
        return err("Invalid release information. Try later.")
    except ValueError as e:
        return err(str(e))


@app.get("/api/mode")
def mode():
    return jsonify(native=NATIVE["on"], version=__version__, bg=MODE["bg"], keep=MODE["bg"] and wordaddin.keep_ready())


@app.get("/api/state")
def state():
    L = lib()
    return jsonify(items=L.all_items(), collections=L.collections(), types=TYPES, folder=L.folder,
                   settings={**{k: L.setting(k) for k in ("style", "locale", "recent_styles", "columns", "sort", "theme")},
                             "auto_import": L.setting("auto_import", True), "online_where": L.setting("online_where", "all"),
                             "online_keys": {k: bool(v) for k, v in (L.setting("online_keys", {}) or {}).items()}},
                   version=__version__)


@app.post("/api/settings")
def settings():
    j = body()
    for k, v in j.items():
        if k in ("style", "locale", "recent_styles", "columns", "sort", "theme", "auto_import", "online_where"):
            lib().set_setting(k, v)
        if k == "online_keys" and isinstance(v, dict):
            cur = dict(lib().setting("online_keys", {}) or {})
            for x in ("s2", "openalex"):  # only the keys sent are changed
                if v.get(x) is not None:
                    cur[x] = str(v[x]).strip()
            lib().set_setting("online_keys", cur)
        if k == "watch_dir":
            v = (v or "").strip().strip('"')
            if v and not os.path.isdir(os.path.expanduser(v)):
                return err("This folder does not exist: " + v)
            lib().set_setting("watch_dir", os.path.abspath(os.path.expanduser(v)) if v else "")
    return jsonify(ok=True)


# ====================================================================== items
@app.post("/api/items")
def add_item():
    j = body()
    items = j.get("items") or [j.get("item") or {}]
    if not isinstance(items, list) or not all(isinstance(it, dict) for it in items):
        return err("The request could not be read (each reference must be an object).")
    ids = [lib().add(it, j.get("collection"), it.pop("_tags", [])) for it in items]
    return jsonify(ids=ids, items=[lib().get(i) for i in ids])


@app.put("/api/items/<int:iid>")
def update_item(iid):
    j = body()
    if not isinstance(j.get("item", {}), dict):
        return err("The request could not be read (the reference must be an object).")
    if not lib().get(iid):
        return err("This reference no longer exists. The changes were not saved.", 404)
    lib().update(iid, j.get("item", {}))
    if "tags" in j:
        lib().set_tags(iid, j["tags"])
    return jsonify(item=lib().get(iid))


@app.post("/api/items/trash")
def trash():
    j = body()
    lib().trash(j.get("ids", []), restore=bool(j.get("restore")))
    return jsonify(ok=True)


@app.post("/api/items/purge")
def purge():
    lib().purge(body().get("ids", []))
    return jsonify(ok=True)


@app.post("/api/trash/empty")
def empty_trash():
    return jsonify(removed=lib().empty_trash())


@app.post("/api/items/star")
def star():
    j = body()
    for i in j.get("ids", []):
        lib().star(i, bool(j.get("on")))
    return jsonify(ok=True)


# ====================================================================== lookup / import
@app.post("/api/lookup")
def do_lookup():
    q = body().get("q", "")
    try:
        return jsonify(lookup.lookup(q))
    except LookupError as e:
        return err(str(e))


KIND_NAMES = {"ris": "RIS", "bibtex": "BibTeX", "endnotexml": "EndNote XML", "csljson": "CSL-JSON", "pubmed": "PubMed",
              "enw": "EndNote tagged", "refworks": "RefWorks"}


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            if enc == "utf-16" and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


ATTACH_EXT = (".pdf", ".epub", ".djvu", ".doc", ".docx", ".odt", ".rtf", ".ppt", ".pptx")


def import_bytes(raw: bytes, filename: str = "", cid=None, attach: bool = False):
    """Parse a reference file and add its references. Returns (new ids, format name, files attached).

    Reference files exported by EndNote, Zotero or Mendeley can name the PDF that belongs to a reference. Such
    files are attached only when attach is True (you chose or opened the reference file yourself; never for
    files noticed in Downloads or for pasted text) and only when they are documents (PDF, Word, e-book...), so a
    reference file from the internet cannot make PolyCite copy your private files into the library."""
    items, kind = formats.parse_any(_decode(raw), filename or "")
    if not items:
        raise ValueError("No references were found in this file.")
    L = lib()
    new_ids, attached = [], 0
    for it in items:
        tags = it.pop("_tags", [])
        files = it.pop("_files", [])
        it.pop("_key", None)
        iid = L.add(it, cid, tags)
        new_ids.append(iid)
        for p in files:  # file paths written by EndNote/Zotero/Mendeley exports, if they exist on this computer
            p = re.sub(r"^file://", "", str(p)).strip()
            if attach and p and p.lower().endswith(ATTACH_EXT) and os.path.isfile(p) \
                    and os.path.getsize(p) <= 300 * 1024 * 1024:
                try:
                    L.add_file(iid, p)
                    attached += 1
                except OSError:
                    pass
    return new_ids, KIND_NAMES.get(kind, kind), attached


@app.post("/api/import")
def do_import():
    f = request.files.get("file")
    if not f:
        return err("Choose a file to import.")
    try:
        ids, kind, attached = import_bytes(f.read(), f.filename or "", request.form.get("collection", type=int), attach=True)
    except ValueError as e:
        return err(str(e))
    return jsonify(ids=ids, kind=kind, attached=attached)


# ====================================================================== events shown in the window
EVENTS: List[Dict] = []
_ev_lock = threading.Lock()
_ev_seq = [0]


def push_event(**e):
    with _ev_lock:
        _ev_seq[0] += 1
        e["id"] = _ev_seq[0]
        EVENTS.append(e)
        del EVENTS[:-50]


@app.get("/api/events")
def events():
    since = request.args.get("since", 0, type=int)
    with _ev_lock:
        return jsonify(events=[e for e in EVENTS if e["id"] > since], last=_ev_seq[0])


REF_EXT = (".ris", ".enw", ".bib", ".bibtex", ".nbib", ".txt", ".xml", ".json")


def import_path(path: str, source: str) -> None:
    """Import a reference file from disk (double-clicked, opened with PolyCite, or downloaded) and tell the window."""
    name = os.path.basename(path)
    try:
        if os.path.getsize(path) > 50 * 1024 * 1024:
            raise ValueError("The file is too large.")
        with open(path, "rb") as fh:
            ids, kind, _ = import_bytes(fh.read(), name, attach=(source == "opened"))
        push_event(kind="import", file=name, n=len(ids), ids=ids, format=kind, source=source)
    except Exception as e:  # noqa: BLE001
        push_event(kind="import_error", file=name, error=str(e), source=source)


def _window_alive() -> bool:
    return bool(WINDOW["pid"]) and time.time() - WINDOW["seen"] < 4.0


def _start_cmd(flag: str) -> List[str]:
    """How to start PolyCite again: the same Python and start script, with --background or --window."""
    if getattr(sys, "frozen", False):  # a packaged app: the program itself
        return [sys.executable, flag]
    cmd = [sys.executable]
    if sys.flags.isolated:
        cmd.append("-I")
    if sys.flags.dont_write_bytecode:
        cmd.append("-B")
    return cmd + [os.path.abspath(sys.argv[0]), flag]


def _spawn(flag: str) -> bool:
    try:
        kw = {"close_fds": True, "cwd": os.path.dirname(os.path.abspath(sys.argv[0])) or None,
              "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if sys.platform == "win32":
            kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # detached, own group, no console
        subprocess.Popen(_start_cmd(flag), **kw)
        return True
    except Exception as e:  # noqa: BLE001
        print("could not start PolyCite", flag, e)
        return False


def _focus_window():
    if MODE["bg"]:  # the window is another process: ask it to come forward, or open a new one
        if _window_alive():
            WINDOW["focus"] = True
        elif time.time() - WINDOW["spawned"] > 8:
            WINDOW["spawned"] = time.time()
            _spawn("--window")
        return
    if not NATIVE["on"]:
        return
    try:
        import webview
        for w in webview.windows:
            w.restore()
            w.show()
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- Word windows (dialogs) of the PolyCite tab
# A dialog cannot reach the Word document; the ribbon's command page can. The command page puts the document's state here,
# the dialog reads it, sends its choices back through Office (messageParent), and waits for the new state (rev).
WORD_SESS: Dict[str, Dict] = {}
_ws_lock = threading.Lock()


@app.post("/api/word/session")
def word_session_new():
    import secrets
    t = secrets.token_hex(8)
    with _ws_lock:
        for k in [k for k, v in WORD_SESS.items() if time.time() - v["at"] > 6 * 3600]:
            WORD_SESS.pop(k, None)
        WORD_SESS[t] = {"data": body().get("data"), "rev": 1, "at": time.time()}
    return jsonify(t=t)


@app.route("/api/word/session/<t>", methods=["GET", "POST"])
def word_session(t):
    with _ws_lock:
        s = WORD_SESS.get(t)
        if not s:
            return err("This PolyCite window has expired. Close it and click the button in Word again.", 404)
        if request.method == "POST":
            s["data"] = body().get("data")
            s["rev"] += 1
            s["at"] = time.time()
        return jsonify(data=s["data"], rev=s["rev"])


@app.post("/api/focus")
def focus():
    """The Word ribbon's Open PolyCite button: bring the program window to the front."""
    _focus_window()
    return jsonify(ok=True)


@app.post("/api/open_files")
def open_files():
    """Another PolyCite start (a double-clicked file) hands its files to this running PolyCite."""
    paths = [p for p in (body().get("paths") or []) if isinstance(p, str) and os.path.isfile(p)]
    for p in paths:
        import_path(p, "opened")
    if not body().get("opening_window"):
        _focus_window()
    return jsonify(ok=True, n=len(paths))


# ---------------------------------------------------------------- automatic import from Downloads
def _looks_like_refs(path: str) -> bool:
    try:
        with open(path, "rb") as fh:
            head = _decode(fh.read(8192))
        return formats.detect(head, os.path.basename(path)) in ("ris", "enw", "refworks", "bibtex", "pubmed") or \
            path.lower().endswith((".ris", ".enw", ".bib", ".bibtex", ".nbib"))
    except Exception:  # noqa: BLE001
        return False


def watch_dir() -> str:
    """The folder whose new reference files are imported: the user's choice, else Downloads."""
    try:
        d = lib().setting("watch_dir", "")
    except Exception:  # noqa: BLE001
        d = ""
    return d if d and os.path.isdir(d) else downloads_dir()


def _scan_refs(d: str) -> Dict[str, tuple]:
    out = {}
    try:
        for e in os.scandir(d):
            if e.is_file() and e.name.lower().endswith(REF_EXT[:6]):
                st = e.stat()
                out[e.path] = (st.st_mtime, st.st_size)
    except OSError:
        pass
    return out


def _skip_name(name: str) -> bool:
    return name.startswith("PolyCite ") or any(
        name == n or name.startswith(os.path.splitext(n)[0] + " (") for n, t in list(OWN_FILES.items()) if time.time() - t < 1800)


WATCH = {"seen": {}, "dir": None, "checked": 0.0}
_watch_lock = threading.Lock()


def _remember(seen: Dict[str, tuple], d: str) -> None:
    try:
        lib().set_setting("dl_seen", {"dir": d, "t": time.time(), "files": {p: list(v) for p, v in seen.items()}})
    except Exception:  # noqa: BLE001
        pass


def _import_new(now: Dict[str, tuple], seen: Dict[str, tuple], newer_than: float = 0.0) -> int:
    n = 0
    for p, st in sorted(now.items(), key=lambda x: x[1][0]):
        if tuple(seen.get(p, ())) == tuple(st):
            continue
        seen[p] = st
        if st[1] == 0 or st[0] < newer_than or _skip_name(os.path.basename(p)):
            continue
        if _looks_like_refs(p):
            import_path(p, "downloads")
            n += 1
    return n


def check_downloads_now(minutes: float = 60) -> int:
    """'Check now': import reference files saved in the watched folder in the last hour that were not imported yet."""
    with _watch_lock:
        d = watch_dir()
        now = _scan_refs(d)
        n = _import_new(now, WATCH["seen"] if WATCH["dir"] == d else {}, time.time() - minutes * 60)
        WATCH["seen"].update(now); WATCH["dir"] = d
        _remember(WATCH["seen"], d)
        return n


def _watch_downloads():
    """Import reference files that appear in Downloads (e.g. from Google Scholar's RefMan/EndNote/BibTeX links).
    Files downloaded while PolyCite was closed are imported when it starts (up to 14 days old); files that were
    there before, and files PolyCite wrote itself, are left alone."""
    pending: Dict[str, tuple] = {}
    d = watch_dir()
    now = _scan_refs(d)
    try:
        prev = lib().setting("dl_seen", None)
        on = lib().setting("auto_import", True)
    except Exception:  # noqa: BLE001
        prev, on = None, False
    with _watch_lock:
        WATCH["dir"] = d
        if prev and prev.get("dir") == d and on:  # catch up on what arrived while PolyCite was closed
            WATCH["seen"] = {p: tuple(v) for p, v in (prev.get("files") or {}).items()}
            time.sleep(1.5)  # let the window start listening first
            _import_new(now, WATCH["seen"], max(float(prev.get("t", 0)) - 120, time.time() - 14 * 86400))
        WATCH["seen"] = dict(now)
        _remember(WATCH["seen"], d)
    while True:
        time.sleep(2.5)
        try:
            on = lib().setting("auto_import", True)
        except Exception:  # noqa: BLE001
            on = False
        with _watch_lock:
            d = watch_dir()
            now = _scan_refs(d)
            if d != WATCH["dir"]:  # another folder chosen: start from what is in it now
                WATCH["dir"], WATCH["seen"] = d, dict(now)
                pending.clear(); _remember(WATCH["seen"], d)
                continue
            seen = WATCH["seen"]
            if not on:
                if seen != now:
                    seen.clear(); seen.update(now); _remember(seen, d)
                pending.clear()
                continue
            changed = False
            for p, st in now.items():
                if tuple(seen.get(p, ())) == st:
                    continue
                if pending.get(p) != st:  # wait until the download has finished (same size twice)
                    pending[p] = st
                    continue
                pending.pop(p, None)
                _import_new({p: st}, seen)
                changed = True
            for p in [p for p in seen if p not in now]:  # deleted files
                seen.pop(p); changed = True
            if changed:
                _remember(seen, d)
            WATCH["checked"] = time.time()


# ---------------------------------------------------------------- watched folders for PDFs (like Mendeley's Watch Folder)
# PDFs saved in a watched folder (and its subfolders) become references by themselves: PolyCite reads the DOI, arXiv ID
# or title, fetches the details, and adds the reference with the PDF attached. A PDF whose DOI is already in the library
# is attached to that reference instead; a PDF that is already in the library (same file) is never added twice.
PDFW = {"busy": False, "file": "", "done": 0, "queued": 0, "last": None, "wake": threading.Event(), "seen": None}
_pdfw_lock = threading.Lock()
MAX_WATCH_FILES = 20000


def pdfwatch_conf() -> Dict:
    try:
        c = lib().setting("pdf_watch", None) or {}
    except Exception:  # noqa: BLE001
        c = {}
    dirs = [{"path": str(d["path"]), "sub": bool(d.get("sub", True))} for d in (c.get("dirs") or [])
            if isinstance(d, dict) and d.get("path")]
    return {"on": bool(c.get("on", True)), "dirs": dirs}


def _save_pdfwatch(c: Dict) -> None:
    lib().set_setting("pdf_watch", {"on": bool(c.get("on", True)), "dirs": c.get("dirs", [])})


def _scan_pdfs(dirs) -> Dict[str, tuple]:
    out: Dict[str, tuple] = {}
    libroot = os.path.realpath(lib().folder)

    def take(e):
        n = e.name
        if n.lower().endswith(".pdf") and not n.startswith((".", "~$")):
            try:
                st = e.stat()
            except OSError:
                return
            if st.st_size > 0:
                out[os.path.realpath(e.path)] = (st.st_mtime, st.st_size)

    for d in dirs:
        root = d["path"]
        if not os.path.isdir(root):
            continue
        stack = [(root, 0)]
        while stack and len(out) < MAX_WATCH_FILES:
            folder, depth = stack.pop()
            if os.path.realpath(folder) == libroot or inside(os.path.realpath(folder), libroot):
                continue  # never the library's own files
            try:
                with os.scandir(folder) as it:
                    for e in it:
                        if e.is_file(follow_symlinks=False):
                            take(e)
                        elif d.get("sub", True) and depth < 8 and e.is_dir(follow_symlinks=False) and not e.name.startswith((".", "$")):
                            stack.append((e.path, depth + 1))
            except OSError:
                continue
    return out


def _doi_index() -> Dict[str, int]:
    idx = {}
    for d in lib().all_items():
        if d.get("DOI") and not d.get("_meta", {}).get("deleted"):
            idx[formats.norm_doi(d["DOI"]).lower()] = d["id"]
    return idx


def import_watched_pdf(path: str, folder: str = "") -> Dict:
    """One PDF from a watched folder: skipped when the same file is in the library, attached to the reference with
    the same DOI, or added as a new reference with its details."""
    name = os.path.basename(path)
    if os.path.getsize(path) > 300 * 1024 * 1024:
        raise ValueError("The file is too large.")
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"%PDF") and b"%PDF" not in data[:1024]:
        raise ValueError("This is not a PDF file.")
    sha = hashlib.sha1(data).hexdigest()
    known = lib().item_with_file(sha)
    if known:
        return {"status": "known", "id": known}
    try:
        r = pdfmeta.recognise(data)
    except Exception as e:  # noqa: BLE001
        r = {"item": None, "how": f"could not be read ({e})"}
    it = r.get("item") or None
    recognised = bool(it) and r.get("how") != "not recognised"
    target = None
    if it and it.get("DOI"):
        target = _doi_index().get(formats.norm_doi(it["DOI"]).lower())
    if target:
        lib().add_file(target, path)
        return {"status": "attached", "id": target, "how": r.get("how", ""), "recognised": True}
    iid = lib().add(it if recognised else {"type": "article-journal", "title": os.path.splitext(name)[0]})
    lib().add_file(iid, path)
    return {"status": "added", "id": iid, "how": r.get("how", ""), "recognised": recognised}


def _pdf_seen() -> Dict[str, tuple]:
    """The PDFs of the watched folders already handled (shared by the watcher and the Watched Folders window)."""
    if PDFW.get("seen") is None:
        try:
            PDFW["seen"] = {p: tuple(v) for p, v in (lib().setting("pdf_seen", None) or {}).items()}
        except Exception:  # noqa: BLE001
            PDFW["seen"] = {}
    return PDFW["seen"]


def _watch_pdfs():
    """Checks the watched folders every few seconds. A file is taken once its size has stopped changing (a download or a
    copy has finished). What was seen is remembered, so PDFs added while PolyCite was closed are imported at the start."""
    time.sleep(2.0)
    try:
        lib().fill_fingerprints()
    except Exception:  # noqa: BLE001
        pass
    pending: Dict[str, tuple] = {}
    while True:
        PDFW["wake"].wait(4.0)
        PDFW["wake"].clear()
        try:
            conf = pdfwatch_conf()
            if not conf["on"] or not conf["dirs"]:
                PDFW.update(queued=0)
                continue
            now = _scan_pdfs(conf["dirs"])
            seen = _pdf_seen()
            own = {os.path.realpath(p) for p in OWN_PATHS}
            todo = [p for p, st in now.items() if tuple(seen.get(p, ())) != st and p not in own]
            PDFW["queued"] = len(todo)
            changed = False
            for p in sorted(todo, key=lambda q: now[q][0]):
                st = now[p]
                if pending.get(p) != st:  # first sight: wait until it no longer grows
                    pending[p] = st
                    continue
                pending.pop(p, None)
                folder = next((d["path"] for d in conf["dirs"] if inside(p, os.path.realpath(d["path"]))), "")
                with _pdfw_lock:
                    PDFW.update(busy=True, file=os.path.basename(p))
                    try:
                        res = import_watched_pdf(p, folder)
                        if res["status"] != "known":
                            push_event(kind="pdf_watch", file=os.path.basename(p), ids=[res["id"]], status=res["status"],
                                       recognised=res.get("recognised", False), how=res.get("how", ""), folder=folder)
                        PDFW["done"] += 1
                    except Exception as e:  # noqa: BLE001
                        push_event(kind="import_error", file=os.path.basename(p), error=str(e), source="watched folder")
                    finally:
                        PDFW.update(busy=False, file="", last=time.time())
                seen[p] = st
                changed = True
                PDFW["queued"] = max(0, PDFW["queued"] - 1)
            for p in [p for p in seen if p not in now]:
                seen.pop(p)
                changed = True
            if changed:
                with _pdfw_lock:
                    lib().set_setting("pdf_seen", {p: list(v) for p, v in seen.items()})
        except Exception as e:  # noqa: BLE001
            print("watched folders:", e)


def _watch_info() -> Dict:
    conf = pdfwatch_conf()
    out = []
    for d in conf["dirs"]:
        n = len(_scan_pdfs([d])) if os.path.isdir(d["path"]) else 0
        out.append({**d, "exists": os.path.isdir(d["path"]), "pdfs": n})
    return {"on": conf["on"], "dirs": out, "busy": PDFW["busy"], "file": PDFW["file"], "queued": PDFW["queued"],
            "done": PDFW["done"], "dialog": NATIVE["on"]}


@app.get("/api/pdfwatch")
def pdfwatch_get():
    return jsonify(_watch_info())


@app.post("/api/pdfwatch")
def pdfwatch_set():
    """add (path, sub, existing = also import the PDFs already in it), remove (path), sub (path, sub), on (on)."""
    j = body()
    conf = pdfwatch_conf()
    act = j.get("action")
    if act == "count":   # how many PDFs are in a folder already (asked before adding it)
        p = os.path.expanduser(str(j.get("path") or "").strip().strip('"'))
        if not p or not os.path.isdir(p):
            return err("That folder was not found. Choose an existing folder.")
        return jsonify(path=os.path.realpath(p), pdfs=len(_scan_pdfs([{"path": p, "sub": bool(j.get("sub", True))}])))
    if act == "add":
        p = os.path.expanduser(str(j.get("path") or "").strip().strip('"'))
        if not p or not os.path.isdir(p):
            return err("That folder was not found. Choose an existing folder.")
        p = os.path.realpath(p)
        if os.path.dirname(p) == p:
            return err("Choose a folder, not a whole drive.")
        libroot = os.path.realpath(lib().folder)
        if p == libroot or inside(p, libroot):
            return err("This is PolyCite's own library folder. Choose the folder where you save your PDFs.")
        if any(os.path.realpath(d["path"]) == p for d in conf["dirs"]):
            return err("This folder is already watched.")
        entry = {"path": p, "sub": bool(j.get("sub", True))}
        conf["dirs"].append(entry)
        present = _scan_pdfs([entry])
        if not j.get("existing", True):  # only PDFs saved from now on
            with _pdfw_lock:
                seen = _pdf_seen()
                seen.update(present)
                lib().set_setting("pdf_seen", {k: list(v) for k, v in seen.items()})
        _save_pdfwatch(conf)
        PDFW["wake"].set()
        return jsonify(**_watch_info(), present=len(present))
    if act == "remove":
        p = str(j.get("path") or "")
        conf["dirs"] = [d for d in conf["dirs"] if d["path"] != p]
    elif act == "sub":
        for d in conf["dirs"]:
            if d["path"] == j.get("path"):
                d["sub"] = bool(j.get("sub"))
    elif act == "on":
        conf["on"] = bool(j.get("on"))
    else:
        return err("Unknown action.")
    _save_pdfwatch(conf)
    PDFW["wake"].set()
    return jsonify(_watch_info())


@app.post("/api/pdfwatch/check")
def pdfwatch_check():
    PDFW["wake"].set()
    return jsonify(_watch_info())


@app.get("/api/watch")
def watch_info():
    return jsonify(dir=watch_dir(), downloads=downloads_dir(), custom=bool(lib().setting("watch_dir", "")),
                   on=lib().setting("auto_import", True), files=len(WATCH["seen"]))


@app.post("/api/watch/check")
def watch_check():
    return jsonify(n=check_downloads_now(float(body().get("minutes", 60))))


# ---------------------------------------------------------------- Search Online (Semantic Scholar, OpenAlex)
def _library_index():
    by_doi, by_title = {}, {}
    for d in lib().all_items():
        if d.get("_meta", {}).get("deleted"):
            continue
        if d.get("DOI"):
            by_doi[formats.norm_doi(d["DOI"]).lower()] = d["id"]
        t = online._tkey(d.get("title", ""))
        if len(t) > 12:
            by_title[t] = d["id"]
    return by_doi, by_title


def _in_library(c, idx):
    by_doi, by_title = idx
    if c.get("DOI") and c["DOI"].lower() in by_doi:
        return by_doi[c["DOI"].lower()]
    return by_title.get(online._tkey(c.get("title", "")))


@app.post("/api/online/search")
def online_search():
    j = body()
    try:
        res, msgs = online.search(str(j.get("q", "")), str(j.get("where") or "both"), int(j.get("limit") or 20),
                                  str(j.get("year") or ""), lib().setting("online_keys", {}) or {})
    except online.SearchError as e:
        return err(str(e))
    idx = _library_index()
    for r in res:
        r["in_library"] = _in_library(r["csl"], idx)
    return jsonify(results=res, messages=msgs)


@app.post("/api/online/add")
def online_add():
    """Add search results; references already in the library are not added twice."""
    j = body()
    idx = _library_index()
    todo, existing = [], []
    for c in (j.get("items") or [])[:100]:
        if not isinstance(c, dict) or not c.get("title"):
            continue
        hit = _in_library(c, idx)
        (existing.append(hit) if hit else todo.append(c))
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as ex:
        full = list(ex.map(online.complete, todo))
    ids = [lib().add(it, j.get("collection")) for it in full]
    return jsonify(ids=ids, existing=existing, items=[lib().get(i) for i in ids])


@app.post("/api/import_text")
def import_text():
    """References pasted as text (RIS, BibTeX, EndNote, RefWorks, PubMed), e.g. Google Scholar's BibTeX page."""
    j = body()
    t = str(j.get("text") or "").strip()
    if not t:
        return err("Paste the references first.")
    try:
        ids, kind, _ = import_bytes(t.encode("utf-8"), "pasted.txt", j.get("collection"))
    except ValueError as e:
        return err(str(e))
    return jsonify(ids=ids, kind=kind)


def _running_file() -> str:
    return os.path.join(os.path.dirname(wordaddin.config_dir()), "running.json")


def _handoff(files) -> bool:
    """If PolyCite is already running, give it the files (or bring it to the front) and return True."""
    try:
        with open(_running_file(), encoding="utf-8") as fh:
            port = int(json.load(fh)["port"])
    except Exception:  # noqa: BLE001
        return False
    try:
        import urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/open_files", data=json.dumps({"paths": files}).encode(),
                                     headers={"Content-Type": "application/json", TOKEN_HEADER: session_token()})
        with opener.open(req, timeout=5) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def _mac_open_hook():
    """macOS: files double-clicked in Finder (or dropped on the Dock icon) arrive as an 'open documents' event."""
    try:
        import objc
        from webview.platforms import cocoa

        def application_openFiles_(self, app_, names):
            for n in list(names):
                threading.Thread(target=import_path, args=(str(n), "opened"), daemon=True).start()
            try:
                app_.replyToOpenOrPrint_(0)
            except Exception:  # noqa: BLE001
                pass
        objc.classAddMethods(cocoa.BrowserView.AppDelegate,
                             [objc.selector(application_openFiles_, selector=b"application:openFiles:", signature=b"v@:@@")])
    except Exception as e:  # noqa: BLE001
        print("open-file hook:", e)


@app.post("/api/export")
def do_export():
    j = body()
    fmt = j.get("format", "ris")
    ids = set(j.get("ids") or [])
    items = [d for d in lib().all_items() if (not ids or d["id"] in ids) and not d["_meta"]["deleted"]]
    if fmt == "ris":
        data, ext, mime = formats.write_ris(items), "ris", "application/x-research-info-systems"
    elif fmt == "bibtex":
        data, ext, mime = formats.write_bibtex(items), "bib", "application/x-bibtex"
    else:
        data, ext, mime = formats.write_csljson(items), "json", "application/json"
    return deliver(data.encode("utf-8"), f"{j.get('name') or 'PolyCite library'}.{ext}", mime)


# ====================================================================== collections, tags, notes
@app.post("/api/collections")
def add_collection():
    j = body()
    parent = j.get("parent")
    if parent is not None and parent not in [c["id"] for c in lib().collections()]:
        return err("That folder does not exist.")
    return jsonify(id=lib().add_collection(str(j.get("name", "")), parent), collections=lib().collections())


@app.put("/api/collections/<int:cid>")
def rename_collection(cid):
    j = body()
    if "name" in j:
        lib().rename_collection(cid, j["name"])
    if "parent" in j:
        parent = j["parent"]
        if parent is not None:
            cols = {c["id"]: c.get("parent") for c in lib().collections()}
            if not isinstance(parent, int) or parent not in cols or cid not in cols:
                return err("That folder does not exist.")
            up, seen = parent, set()
            while up is not None and up not in seen:  # walk up from the new parent: it must not lead back here
                if up == cid:
                    return err("A folder cannot be moved into itself or into one of its own subfolders.")
                seen.add(up)
                up = cols.get(up)
        lib()._x("UPDATE collections SET parent=? WHERE id=?", (parent, cid))
    return jsonify(collections=lib().collections())


@app.delete("/api/collections/<int:cid>")
def delete_collection(cid):
    lib().delete_collection(cid)
    return jsonify(collections=lib().collections())


@app.post("/api/file_into")
def file_into():
    j = body()
    lib().file_into(j.get("ids", []), int(j["collection"]), bool(j.get("remove")))
    return jsonify(ok=True)


@app.post("/api/tags")
def tags():
    j = body()
    L = lib()
    act = j.get("action")
    if act == "add":
        L.add_tag(j.get("ids", []), j["tag"])
    elif act == "rename":
        L.rename_tag(j["old"], j["new"])
    elif act == "delete":
        L.delete_tag(j["tag"])
    elif act == "remove":
        for i in j.get("ids", []):
            L._x("DELETE FROM tags WHERE item_id=? AND tag=?", (i, j["tag"]))
    return jsonify(ok=True)


@app.get("/api/notes/<int:iid>")
def notes(iid):
    return jsonify(notes=lib().notes(iid))


@app.post("/api/notes")
def save_note():
    j = body()
    tags = j.get("tags") if isinstance(j.get("tags"), list) else None
    iid = int(j["item_id"])
    if not lib().get(iid):
        return err("This reference no longer exists. Copy your note before closing.", 404)
    if j.get("id") and not any(n["id"] == int(j["id"]) for n in lib().notes(iid)):
        return err("This note no longer exists on this reference. Your changes are still open.", 409)
    nid = lib().save_note(iid, j.get("html", ""), j.get("id"), tags)
    return jsonify(id=nid, notes=lib().notes(int(j["item_id"])))


@app.get("/api/notebook")
def notebook():
    """Every highlight, page note and note of the library, for the Notes & Highlights window."""
    return jsonify(annotations=lib().all_annotations(), notes=lib().all_notes())


@app.post("/api/summary")
def summary_file():
    """A summary of highlights and notes as a Word (.docx) or PDF file, saved in Downloads."""
    j = body()
    fmt = "pdf" if j.get("format") == "pdf" else "docx"
    sections = j.get("sections") if isinstance(j.get("sections"), list) else []
    if not sections:
        return err("There are no highlights or notes to put in a summary.")
    title = str(j.get("title") or "Highlights and notes")[:200]
    try:
        data = summary.to_pdf(sections, title) if fmt == "pdf" else summary.to_docx(sections, title)
    except Exception as e:  # noqa: BLE001
        return err(f"The summary could not be made: {e}")
    name = re.sub(r"[\\/:*?\"<>|]+", "_", str(j.get("name") or title))[:120].strip() or "Highlights and notes"
    p = downloads_path(name + "." + fmt)
    with open(p, "wb") as fh:
        fh.write(data)
    warn = summary.pdf_limits(sections) if fmt == "pdf" else ""
    return jsonify(path=p, warning=warn)


@app.delete("/api/notes/<int:nid>")
def delete_note(nid):
    lib().delete_note(nid)
    return jsonify(ok=True)


# ====================================================================== files and PDFs
@app.post("/api/files/<int:iid>")
def attach(iid):
    fs = request.files.getlist("file")
    if not fs:
        return err("Choose a file.")
    ids = [lib().add_file_bytes(iid, f.filename or "file.pdf", f.read()) for f in fs]
    return jsonify(ids=ids, item=lib().get(iid))


@app.post("/api/pdf_import")
def pdf_import():
    """Drop PDFs: each is recognised (DOI, arXiv, title) and becomes a reference with the PDF attached."""
    fs = request.files.getlist("file")
    cid = request.form.get("collection", type=int)
    out = []
    for f in fs:
        data = f.read()
        name = f.filename or "document.pdf"
        try:
            r = pdfmeta.recognise(data)
        except Exception as e:  # noqa: BLE001
            r = {"item": None, "how": f"could not be read ({e})"}
        it = r["item"] or {"type": "article-journal", "title": os.path.splitext(name)[0]}
        iid = lib().add(it, cid)
        lib().add_file_bytes(iid, name, data)
        out.append({"id": iid, "file": name, "how": r["how"], "recognised": r["how"] != "not recognised" and bool(r["item"])})
    return jsonify(results=out)


@app.post("/api/recognise/<int:iid>")
def recognise_again(iid):
    """Re-reads the item's PDF and replaces empty fields with the details found online."""
    it = next((d for d in lib().all_items() if d["id"] == iid), None)  # with its list of attached files
    if not it:
        return err("This reference no longer exists.", 404)
    files = it.get("_meta", {}).get("files", [])
    pdf = next((f for f in files if f["pdf"]), None)
    if not pdf:
        return err("This reference has no PDF.")
    with open(lib().file_path(pdf["id"]), "rb") as fh:
        r = pdfmeta.recognise(fh.read())
    if not r["item"] or r["how"] == "not recognised":
        return err("The PDF could not be recognised. Look it up by DOI or title instead.")
    # only empty fields are filled: whatever is already in the reference (typed or corrected by hand) is kept
    cur = {k: v for k, v in it.items() if k not in ("id", "_meta")}
    filled = []
    for k, v in r["item"].items():
        if k in ("id", "_meta", "type") or v in (None, "", [], {}):
            continue
        if cur.get(k) in (None, "", [], {}):
            cur[k] = v
            filled.append(k)
    if cur.get("type") in (None, "", "document") and r["item"].get("type"):
        cur["type"] = r["item"]["type"]
    if filled:
        lib().update(iid, cur)
    return jsonify(item=lib().get(iid), how=r["how"], filled=filled)


@app.get("/api/file/<int:fid>")
def get_file(fid):
    p = lib().file_path(fid)
    if not p or not os.path.exists(p):
        return err("The file is missing.", 404)
    return send_file(p, conditional=True)


@app.post("/api/file/<int:fid>/open")
def open_file(fid):
    p = lib().file_path(fid)
    if not p or not os.path.exists(p):
        return err("The file is missing.", 404)
    try:
        open_path(p)
    except Exception as e:  # noqa: BLE001
        return err(f"The file could not be opened: {e}")
    return jsonify(ok=True)


@app.delete("/api/file/<int:fid>")
def delete_file(fid):
    lib().remove_file(fid)
    return jsonify(ok=True)


@app.get("/api/annotations/<int:fid>")
def annotations(fid):
    return jsonify(annotations=lib().annotations(fid), file=lib().file_row(fid))


@app.post("/api/annotations/<int:fid>")
def save_annotation(fid):
    if not lib().file_row(fid):
        return err("This file is no longer in the library.", 404)
    try:
        aid = lib().save_annotation(fid, body())
    except ValueError as e:
        return err(str(e), 404)
    return jsonify(id=aid, annotations=lib().annotations(fid))


@app.delete("/api/annotation/<int:aid>")
def delete_annotation(aid):
    lib().delete_annotation(aid)
    return jsonify(ok=True)


# ====================================================================== duplicates
@app.get("/api/duplicates")
def duplicates():
    return jsonify(groups=dupes.find(lib().all_items()))


@app.post("/api/merge")
def merge():
    j = body()
    ids = [int(x) for x in j.get("ids", [])]
    if len(ids) < 2:
        return err("Choose at least two references to merge.")
    items = [lib().get(i) for i in ids]
    keep = int(j.get("keep") or ids[0])
    lib().merge(keep, [i for i in ids if i != keep], dupes.merged(items))
    return jsonify(item=lib().get(keep))


# ====================================================================== styles and locales
def _zips():
    global _styles_zip, _locales_zip
    if _styles_zip is None:
        _styles_zip = zipfile.ZipFile(os.path.join(DATA, "styles.zip"))
        _locales_zip = zipfile.ZipFile(os.path.join(DATA, "locales.zip"))
    return _styles_zip, _locales_zip


@app.get("/api/styles/index")
def styles_index():
    return send_file(os.path.join(DATA, "styles_index.json"), mimetype="application/json", max_age=86400)


# Styles that the CSL project renamed: documents and settings that still use the old name get the new style.
STYLE_RENAMED = {"vancouver": "nlm-citation-sequence", "vancouver-superscript": "nlm-citation-sequence-superscript",
                 "vancouver-brackets": "nlm-citation-sequence", "vancouver-author-date": "nlm-name-year",
                 "harvard1": "harvard-cite-them-right", "chicago-note-bibliography": "chicago-notes-bibliography",
                 "chicago-fullnote-bibliography": "chicago-notes-bibliography", "mla": "modern-language-association",
                 "ama": "american-medical-association", "nlm": "nlm-citation-sequence"}


@app.get("/api/style/<sid>")
def style(sid):
    sz, _ = _zips()
    sid = re.sub(r"[^a-z0-9\-]", "", sid.lower())
    sid = STYLE_RENAMED.get(sid, sid)
    names = set(sz.namelist())
    if f"{sid}.csl" in names:
        xml = sz.read(f"{sid}.csl").decode("utf-8")
        return Response(xml, mimetype="application/xml")
    if f"dependent/{sid}.csl" in names:
        dep = sz.read(f"dependent/{sid}.csl").decode("utf-8")
        m = re.search(r'<link[^>]*href="[^"]*/([a-z0-9\-]+)"[^>]*rel="independent-parent"', dep) or \
            re.search(r'<link[^>]*rel="independent-parent"[^>]*href="[^"]*/([a-z0-9\-]+)"', dep)
        if not m or f"{m.group(1)}.csl" not in names:
            return err("This style's parent style is missing.", 404)
        xml = sz.read(f"{m.group(1)}.csl").decode("utf-8")
        loc = re.search(r'<style[^>]*default-locale="([^"]+)"', dep)
        if loc and not re.search(r"<style\b[^>]*\bdefault-locale=", xml):
            xml = re.sub(r"<style\b", f'<style default-locale="{loc.group(1)}"', xml, count=1)
        return Response(xml, mimetype="application/xml")
    return err("Style not found.", 404)


@app.get("/api/locale/<lang>")
def locale(lang):
    _, lz = _zips()
    lang = re.sub(r"[^A-Za-z\-]", "", lang)
    names = set(lz.namelist())
    cands = [f"locales-{lang}.xml"]
    if "-" not in lang:
        primary = json.loads(lz.read("locales.json")).get("primary-dialects", {})
        if lang in primary:
            cands.insert(0, f"locales-{primary[lang]}.xml")
    for c in cands:
        if c in names:
            return Response(lz.read(c), mimetype="application/xml")
    return Response(lz.read("locales-en-US.xml"), mimetype="application/xml")


@app.get("/api/locales")
def locales():
    _, lz = _zips()
    return Response(lz.read("locales.json"), mimetype="application/json")


# ====================================================================== Word
def _match(c, items):
    if c.get("rec"):
        return [c["rec"]] if any(d["id"] == c["rec"] for d in items) else []
    a = c.get("author", "")
    parts = re.split(r"\s*(?:&|\band\b|,|\bet al\b\.?)\s*", a)
    fam = fold(parts[0]) if parts else ""
    second = fold(parts[1]) if len(parts) > 1 and parts[1] and "et al" not in a else ""
    yr = c.get("year", "")
    ynum = re.match(r"\d{4}", yr)
    suffix = yr[4:] if ynum else ""
    cands = []
    for d in items:
        if d["_meta"]["deleted"]:
            continue
        names = d.get("author") or d.get("editor") or []
        if not names:
            continue
        f0 = fold(names[0].get("family") or names[0].get("literal") or "")
        if fam and not (f0 == fam or f0.split(" ")[-1] == fam.split(" ")[-1] or (len(fam) > 3 and f0.startswith(fam))):
            continue
        if second and (len(names) < 2 or fold(names[1].get("family") or names[1].get("literal") or "").split(" ")[-1]
                       != second.split(" ")[-1]):
            continue
        y = year_of(d)
        if ynum and y != ynum.group(0):
            continue
        if yr in ("n.d.", "nd") and y:
            continue
        cands.append(d)
    if len(cands) > 1:  # exact duplicates (same DOI, or same title and year) are not a real choice
        seen, uniq = set(), []
        for d in sorted(cands, key=lambda d: d["id"]):
            key = str(d.get("DOI", "")).lower() or (fold(d.get("title", "")), year_of(d))
            if key not in seen:
                seen.add(key)
                uniq.append(d)
        cands = uniq
    if suffix and len(cands) > 1:
        # Which reference is "2020a" depends on the citation style (each style has its own sort order), so the
        # page works it out with the style in use. The order below (by title) is only the fallback.
        cands.sort(key=lambda d: fold(d.get("title", "")))
        c["suffix"] = suffix[0]
        k = ord(suffix[0]) - ord("a")
        c["suffix_guess"] = cands[k]["id"] if 0 <= k < len(cands) else None
    return [d["id"] for d in cands]


@app.post("/api/word/scan")
def word_scan():
    f = request.files.get("file")
    if not f:
        return err("Choose a Word document (.docx).")
    data = f.read()
    try:
        sc = wordfmt.scan(data)
    except (zipfile.BadZipFile, ValueError, KeyError) as e:
        return err(str(e) if isinstance(e, ValueError) else "This file is not a Word document (.docx). In Word, use "
                   "File > Save As > Word Document (.docx).")
    items = lib().all_items()
    for ph in sc["placeholders"]:
        for c in ph["cites"]:
            c["matches"] = _match(c, items)
    tok = uuid.uuid4().hex
    WORD.clear()
    WORD[tok] = {"name": f.filename or "document.docx", "data": data}
    return jsonify(token=tok, name=WORD[tok]["name"], **sc)


@app.post("/api/word/format")
def word_format():
    j = body()
    w = WORD.get(j.get("token"))
    if not w:
        return err("Scan the document again.")
    try:
        out = wordfmt.write(w["data"], j.get("citations", []), j.get("bibliography", []), j.get("options", {}))
    except ValueError as e:
        return err(str(e))
    base = os.path.splitext(w["name"])[0]
    name = f"{base} (formatted).docx"
    p = downloads_path(name)
    with open(p, "wb") as fh:
        fh.write(out)
    return jsonify(path=p)


@app.post("/api/bibliography_docx")
def bibliography_docx():
    j = body()
    data = wordfmt.bibliography_docx(j.get("entries", []), j.get("options", {}), j.get("title", "References"))
    p = downloads_path((j.get("name") or "Bibliography") + ".docx")
    with open(p, "wb") as fh:
        fh.write(data)
    return jsonify(path=p)


@app.post("/api/open_path")
def api_open_path():
    p = str(body().get("path", ""))
    real = os.path.realpath(p)
    # only files PolyCite saved in Downloads since it started, and files inside the library folder
    if not os.path.isfile(real) or not (real in OWN_PATHS or inside(real, lib().folder)):
        return err("That file cannot be opened from here.")
    try:
        open_path(real)
    except Exception as e:  # noqa: BLE001
        return err(f"It could not be opened: {e}")
    return jsonify(ok=True)


@app.post("/api/save_text")
def save_text():
    j = body()
    name = os.path.basename(str(j.get("name", "file.txt")).replace("\\", "/")) or "file.txt"
    if os.path.splitext(name)[1].lower() not in TEXT_SAVE_EXT:
        name += ".txt"  # only plain text types are written (never a program or script)
    p = downloads_path(name)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(str(j.get("content", "")))
    return jsonify(path=p)


@app.post("/api/backup")
def backup():
    opts = request.get_json(silent=True) or {}
    name = re.sub(r"[^\w .()-]", "_", str(opts.get("name") or "")).strip(" .")[:80]
    p = downloads_path("PolyCite - " + name + ".zip" if name else time.strftime("PolyCite backup %Y-%m-%d.zip"))
    lib().backup(p)
    return jsonify(path=p)


@app.post("/api/restore")
def restore():
    """Replace the library with a backup ZIP. The current library is first backed up to Downloads,
    and kept on disk as "<folder> (before restore <time>)"."""
    global LIB
    f = request.files.get("file")
    if not f:
        return err("Choose a backup ZIP file.")
    tmp = downloads_path("PolyCite restore upload.zip")
    stage = None
    try:
        f.save(tmp)
        try:
            n = Library.check_backup(tmp)
        except (ValueError, zipfile.BadZipFile) as e:
            return err(str(e) if isinstance(e, ValueError) else "This is not a valid ZIP file.")
        L = lib()
        safety = downloads_path(time.strftime("PolyCite backup before restore %Y-%m-%d %H%M.zip"))
        L.backup(safety)
        folder = L.folder
        import tempfile
        stage = tempfile.mkdtemp(prefix=".polycite-restore-", dir=os.path.dirname(os.path.abspath(folder)))
        with zipfile.ZipFile(tmp) as z:
            z.extractall(stage)
        # Validate a fully opened, migrated copy before swapping out the current folder.
        staged = Library(stage)
        try:
            staged.set_setting("online_keys", L.setting("online_keys", {}))
        finally:
            staged.close()
        L.close()
        LIB = None
        old = folder + time.strftime(" (before restore %Y-%m-%d %H%M%S)")
        try:
            os.rename(folder, old)
        except OSError as e:
            LIB = Library(folder)
            return err(f"The library folder is in use, so it could not be replaced ({e}). "
                       "Close other programs that use it (for example a sync app) and try again.")
        try:
            os.rename(stage, folder)
        except OSError as e:
            os.rename(old, folder)
            LIB = Library(folder)
            return err(f"The backup could not be put in place ({e}). Your library is unchanged.")
        LIB = Library(folder)
        return jsonify(items=n, safety=safety, previous=old)
    finally:
        if stage and os.path.isdir(stage):
            import shutil
            shutil.rmtree(stage, ignore_errors=True)
        try:
            os.remove(tmp)
        except OSError:
            pass


@app.post("/api/open_library_folder")
def open_library_folder():
    try:
        open_path(lib().folder)
    except Exception as e:  # noqa: BLE001
        return err(str(e))
    return jsonify(ok=True)


@app.post("/api/quit")
def quit_app():
    """Quit PolyCite. With the background helper, only the window closes: Word keeps working (unless
    "Keep PolyCite ready for Word" is off, or all=true)."""
    j = request.get_json(silent=True) or {}
    if MODE["bg"]:
        WINDOW["close"] = True
        stay = not j.get("all") and wordaddin.keep_ready()
        if not stay:
            threading.Timer(1.5, lambda: os._exit(0)).start()
        return jsonify(ok=True, stays=stay)
    threading.Timer(0.4, lambda: os._exit(0)).start()
    return jsonify(ok=True, stays=False)


# ---- the window process talks to the background helper
@app.post("/api/window/hello")
def window_hello():
    pid = int((request.get_json(silent=True) or {}).get("pid") or 1)
    if _window_alive() and pid != WINDOW["pid"]:
        WINDOW["focus"] = True
        return jsonify(ok=True, existing=True)
    WINDOW.update(pid=pid, ready=False, seen=time.time(), focus=False, close=False)
    return jsonify(ok=True, existing=False)


@app.get("/api/window/ping")
def window_ping():
    pid = int(request.args.get("pid") or 0)
    if pid and pid != WINDOW["pid"]:
        if _window_alive():  # an older window is still open: this one closes
            return jsonify(focus=False, close=True)
        WINDOW["pid"] = pid
    WINDOW["seen"] = time.time()
    WINDOW["ready"] = request.args.get("ready") == "1"
    out = {"focus": WINDOW["focus"], "close": WINDOW["close"]}
    WINDOW["focus"] = False
    if WINDOW["close"]:
        WINDOW.update(close=False, ready=False, pid=0, seen=0.0)
    return jsonify(out)


@app.post("/api/window/bye")
def window_bye():
    data = request.get_json(silent=True) or {}
    pid = int(data.get("pid") or 0)
    if pid == WINDOW["pid"]:
        WINDOW.update(pid=0, ready=False, seen=0.0)
        if not data.get("browser") and not wordaddin.keep_ready():
            # An old window closing must not shut down a new one during a quick restart.
            def stop_if_idle():
                if not WINDOW["pid"] and not wordaddin.keep_ready():
                    os._exit(0)
            threading.Timer(1.0, stop_if_idle).start()
    return jsonify(ok=True)


@app.get("/api/window/state")
def window_state():
    return jsonify(window=_window_alive(), ready=_window_alive() and WINDOW["ready"],
                   pid=WINDOW["pid"], bg=MODE["bg"], version=__version__)


# ====================================================================== Word add-in
@app.get("/word/")
@app.get("/word/<path:name>")
def word_static(name="taskpane.html"):
    if name == "manifest.xml":
        return Response(wordaddin.manifest_xml(), mimetype="application/xml",
                        headers={"Content-Disposition": "attachment; filename=PolyCite-Word-manifest.xml"})
    if name.lower().endswith(".html"):
        return _page(os.path.join(app.static_folder, "word"), name)
    r = send_from_directory(os.path.join(app.static_folder, "word"), name, max_age=0)
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.get("/api/word_addin/status")
def word_addin_status():
    return jsonify(wordaddin.status())


@app.post("/api/word_addin/install")
def word_addin_install():
    try:
        return jsonify(wordaddin.install(app))
    except Exception as e:  # noqa: BLE001
        return err(str(e))


@app.post("/api/word_addin/remove")
def word_addin_remove():
    try:
        return jsonify(wordaddin.remove())
    except Exception as e:  # noqa: BLE001
        return err(str(e))


@app.post("/api/word_addin/autostart")
def word_addin_autostart():
    try:
        wordaddin.set_autostart(bool(body().get("on")))
    except Exception as e:  # noqa: BLE001
        return err(str(e))
    return jsonify(wordaddin.status())


@app.post("/api/word_addin/show_manifest")
def word_addin_show_manifest():
    p = wordaddin.write_manifest()
    try:
        open_path(os.path.dirname(p))
    except Exception as e:  # noqa: BLE001
        return err(str(e))
    return jsonify(path=p)


# ====================================================================== start-up
def _free_port(start: int = 8790) -> int:
    """A port nobody is using: the usual one if possible, otherwise the next free one, otherwise any free port."""
    for p in list(range(start, start + 40)) + [0]:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return s.getsockname()[1]
            except OSError:
                continue
    raise OSError("No free network port was found on this computer.")


class WindowApi:
    """Functions the page can call in its own window (pywebview js_api): the system's Choose Folder dialog."""

    def __init__(self):
        # pywebview recursively inspects public attributes when preparing the JS bridge.
        # Never hand the native window or its properties to that traversal.
        self._window = None
        self._ready = threading.Event()
        self._approved = False

    def desktop_ready(self):
        self._ready.set()
        return True

    def _intercept_close(self):
        # The GUI thread must return before the WebView can run JavaScript.
        if self._approved or not self._window.events.loaded.is_set():
            return True
        def ask():
            try:
                self._window.evaluate_js("setTimeout(()=>{if(window.polyciteClose){window.polyciteClose(true)}"
                                         "else if(confirm('Close PolyCite?')){window.pywebview.api.finish_close()}},0);true")
            except Exception as e:
                print("Close request failed", e)
        timer = threading.Timer(0.05, ask)
        timer.daemon = True
        timer.start()
        return False

    def finish_close(self):
        self._approved = True
        threading.Timer(0.1, self._window.destroy).start()
        return True

    def pick_folder(self, start: str = ""):
        try:
            import webview
            fd = getattr(webview, "FileDialog", None)
            kind = fd.FOLDER if fd is not None else webview.FOLDER_DIALOG
            res = self._window.create_file_dialog(kind, directory=start or os.path.expanduser("~"))
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)}
        if not res:
            return {"cancelled": True}
        return {"path": res if isinstance(res, str) else res[0]}


def _new_window(url: str, api=None):
    import webview
    api = api or WindowApi()
    win = webview.create_window(f"PolyCite {__version__}", url, width=1320, height=860, min_size=(960, 620), js_api=api)
    api._window = win
    win.events.closing += api._intercept_close
    return win


def _try_native(url: str) -> bool:
    if os.environ.get("POLYCITE_BROWSER"):
        return False
    try:
        import webview
    except Exception:
        return False
    try:
        NATIVE["on"] = True
        if sys.platform == "darwin":
            _mac_open_hook()
        _new_window(url)
        webview.start()
        return True
    except Exception:
        NATIVE["on"] = False
        return False


def _http(path: str, port: int, body=None, timeout: float = 3.0):
    """A request to a PolyCite already running on this computer (never through a proxy)."""
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                 headers={"Content-Type": "application/json", TOKEN_HEADER: session_token()})
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "{}")


def _running_helper(timeout=1.0):
    """Port of a running background helper, or None."""
    try:
        with open(_running_file(), encoding="utf-8") as fh:
            info = json.load(fh)
        port = int(info["port"])
        st = _http("/api/window/state", port, timeout=timeout)
        return port if st.get("bg") else None
    except Exception:  # noqa: BLE001
        return None


def _use_helper() -> bool:
    """Windows desktop use: background helper + window process (not when testing, in a browser or as a plain server)."""
    if sys.platform != "win32" or os.environ.get("POLYCITE_BROWSER") or os.environ.get("POLYCITE_NO_BROWSER") \
            or os.environ.get("POLYCITE_SINGLE"):
        return False
    return True


def _start_word():
    try:
        wordaddin.start_https(app)
        if wordaddin.registered():
            wordaddin.register()
            if MODE["bg"]:
                wordaddin.ensure_ready_at_login()
    except Exception as e:
        print("Word add-in server:", e, flush=True)


def _start_services():
    lib()
    # Initialize the shared key once, before the first concurrent browser and Word requests.
    session_token()
    threading.Thread(target=_watch_downloads, daemon=True).start()
    threading.Thread(target=_watch_pdfs, daemon=True).start()
    if not os.environ.get("POLYCITE_NO_WORD"):
        # A slow or unavailable Word catalog should never block the local library.
        threading.Thread(target=_start_word, name="Word integration", daemon=True).start()


def _wait_for_helper(seconds=25):
    # A stale running.json may point to an unresponsive port. Include probe time in the limit.
    deadline = time.monotonic() + seconds
    while (remaining := deadline - time.monotonic()) > 0:
        port = _running_helper(timeout=min(0.65, remaining))
        if port:
            return port
        time.sleep(min(0.2, max(0, deadline - time.monotonic())))
    return None


def _write_running(port: int, mode: str):
    try:
        path = _running_file()
        temp = path + "." + str(os.getpid()) + ".tmp"
        with open(temp, "w", encoding="utf-8") as fh:
            json.dump({"port": port, "pid": os.getpid(), "mode": mode}, fh)
        os.replace(temp, path)
    except OSError as exc:
        print("Cannot record local server address:", exc, flush=True)


def run_background():
    """The quiet helper: library, Downloads watcher and the Word add-in, with no window (started at log-in)."""
    if _running_helper():
        return  # already running
    MODE["bg"] = True
    NATIVE["on"] = True  # the windows are PolyCite's own (exports go to Downloads)
    _start_services()
    port = _free_port()
    _write_running(port, "bg")
    print(f"\nPolyCite helper is running at http://127.0.0.1:{port}/ (library: {lib().folder})\n")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)


def _open_browser(url):
    """Keep the local library reachable when the native WebView cannot start."""
    try:
        if webbrowser.open(url):
            return True
    except Exception as exc:
        print("Browser launch failed:", exc, flush=True)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "Open this address in your browser to use PolyCite.\n" + url,
                                        "PolyCite", 0x40)
    return False


def run_window(port: int) -> bool:
    """Show the library in a separate window process. A slow GUI never blocks the helper."""
    pid = os.getpid()
    url = f"http://127.0.0.1:{port}/"
    try:
        if _http("/api/window/hello", port, {"pid": pid}).get("existing"):
            return True
    except Exception:
        return False
    NATIVE["on"] = True
    api = WindowApi()
    stopped = threading.Event()
    browser = threading.Event()

    def fallback(reason):
        if stopped.is_set() or browser.is_set() or api._ready.is_set():
            return
        browser.set()
        print("Opening the local browser view:", reason, flush=True)
        _open_browser(url)

    def front():
        """Only an explicit request from another instance should restore the window."""
        try:
            win.restore()
            win.show()
            # Keep the user's maximize/restore state on normal launch.
        except Exception:  # noqa: BLE001
            pass
    def ping():
        fails = 0
        while not stopped.wait(1.0):
            try:
                r = _http(f"/api/window/ping?pid={pid}&ready={int(api._ready.is_set())}", port, timeout=3)
                fails = 0
            except Exception:  # noqa: BLE001
                fails += 1
                if fails == 20:
                    try:
                        win.evaluate_js("toast('Library unavailable. Copy any unsaved text before closing.',15000)")
                    except Exception:
                        pass
                continue
            try:
                if r.get("close"):
                    win.destroy()
                    return
                if r.get("focus"):
                    threading.Thread(target=front, daemon=True).start()
            except Exception:  # noqa: BLE001
                pass
    timer = threading.Timer(25, fallback, args=("Desktop window did not finish starting.",))
    timer.daemon = True
    timer.start()
    try:
        import webview
        win = _new_window(url, api)
        win.events.closed += stopped.set
        threading.Thread(target=ping, daemon=True).start()
        webview.start()
    except Exception as exc:
        fallback(str(exc))
    finally:
        stopped.set()
        timer.cancel()
        try:
            _http("/api/window/bye", port, {"pid": pid, "browser": browser.is_set()}, timeout=2)
        except Exception:
            pass
    return True


def main(open_browser: bool = True):
    args = sys.argv[1:]
    files = [os.path.abspath(a) for a in args if os.path.isfile(a)]
    if "--background" in args:
        run_background()
        return
    if _use_helper():
        session_token()
        port = _running_helper()
        if not port and _spawn("--background"):
            port = _wait_for_helper()
        if port:
            if files:
                try:
                    _http("/api/open_files", port, {"paths": files, "opening_window": True}, timeout=5)
                except Exception:  # noqa: BLE001
                    pass
            try:
                if _http("/api/window/state", port).get("window"):
                    _http("/api/focus", port, {})  # a window is already open: bring it forward
                    return
            except Exception:  # noqa: BLE001
                pass
            if run_window(port):
                os._exit(0)
        # the helper could not start: run everything in this process, as before
    elif "--window" in args:
        return  # only the helper opens windows this way
    legacy_main(open_browser, files)


def legacy_main(open_browser: bool, files):
    if not os.environ.get("POLYCITE_NO_HANDOFF") and _handoff(files):
        return  # PolyCite was already open: it imports the files and comes to the front
    _start_services()
    for f in files:
        import_path(f, "opened")
    port = _free_port()
    url = f"http://127.0.0.1:{port}/"
    use_native = open_browser and not os.environ.get("POLYCITE_NO_BROWSER")
    print(f"\nPolyCite {__version__} is running at {url}\nLibrary: {lib().folder}\n")
    _write_running(port, "single")
    if not use_native:
        app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
        return
    threading.Thread(target=lambda: app.run(host="127.0.0.1", port=port, debug=False, threaded=True),
                     daemon=True).start()
    time.sleep(1.0)
    if _try_native(url):
        os._exit(0)
    _open_browser(url)
    while True:
        time.sleep(3600)
