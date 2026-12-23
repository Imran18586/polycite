"""Starts a built PolyCite and uses it like a person would:
add a reference, attach a PDF and open it in the reader, highlight with tags, add a page note, see it in
Notes & Highlights, export the summary to Word and to PDF, watch a folder and save a new PDF there (it must be added
with its details), and quit.

    python packaging/app_smoke_test.py "dist/PolyCite.app/Contents/MacOS/PolyCite"
    python packaging/app_smoke_test.py "C:/Users/me/AppData/Local/Programs/PolyCite/PolyCite.exe"
    python packaging/app_smoke_test.py python3 "$PWD/polycite_app.py"  (from the source)

Only the Python standard library is used, so it runs with any Python."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile

CMD = sys.argv[1:]
HOME = tempfile.mkdtemp(prefix="polycite-smoke-")
env = dict(os.environ, HOME=HOME, USERPROFILE=HOME, APPDATA=os.path.join(HOME, "AppData", "Roaming"),
           LOCALAPPDATA=os.path.join(HOME, "AppData", "Local"), POLYCITE_LIBRARY=os.path.join(HOME, "Library"),
           POLYCITE_NO_BROWSER="1", POLYCITE_NO_WORD="1")
env.pop("POLYCITE_BROWSER", None)
env["XDG_CONFIG_HOME"] = os.path.join(HOME, ".config")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
if sys.platform == "win32":
    config = env["APPDATA"]
elif sys.platform == "darwin":
    config = os.path.join(HOME, "Library", "Application Support")
else:
    config = env["XDG_CONFIG_HOME"]
running = os.path.join(config, "PolyCite", "running.json")
for d in ("Downloads", "Documents", os.path.join("AppData", "Roaming"), os.path.join("AppData", "Local")):
    os.makedirs(os.path.join(HOME, d), exist_ok=True)
proc = subprocess.Popen(CMD, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=HOME)
out_lines = []
threading.Thread(target=lambda: out_lines.extend(proc.stdout), daemon=True).start()
BASE, TOKEN = None, None


def make_pdf(path, lines):
    """A small one-page PDF with real text (no extra packages needed)."""
    text = "BT /F1 14 Tf 72 740 Td 18 TL " + " ".join(
        "(" + ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T*" for ln in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
    with open(path, "wb") as f:
        f.write(out)
    return out


def call(path, body=None, data=None, ctype="application/json", method=None, timeout=120):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=data if data is not None else (json.dumps(body).encode() if body is not None else None),
                                 headers={"X-PolyCite-Token": TOKEN, **({"Content-Type": ctype} if (body is not None or data is not None) else {})})
    try:
        with opener.open(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raw = e.read()
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def check(cond, what):
    print(("ok    " if cond else "FAIL  ") + what, flush=True)
    if not cond:
        raise SystemExit(1)


def find_app():
    # Only connect to the app started in this disposable profile. Scanning
    # unused ports took minutes on Windows and could find an unrelated app.
    try:
        with open(running, encoding="utf-8") as stream:
            port = int(json.load(stream)["port"])
        url = f"http://127.0.0.1:{port}"
        with opener.open(url + "/", timeout=2) as r:
            page = r.read().decode()
        match = re.search(r'var T="([^"]+)"', page)
        if "PolyCite" in page and match:
            return url, match.group(1), page
    except (OSError, KeyError, ValueError):
        pass
    return None, None, ""


try:
    t0 = time.time()
    page = ""
    while time.time() - t0 < 180 and BASE is None:
        BASE, TOKEN, page = find_app()
        if BASE is None:
            if proc.poll() not in (None, 0):
                break      # the program stopped with an error (a launcher that hands over ends with 0)
            time.sleep(1)
    check(BASE is not None, f"the app started ({time.time() - t0:.0f} s)")
    check("<title>PolyCite 1.0.0</title>" in page and "BETA" not in page, "release version")
    hdr = call("/api/mode")
    check(isinstance(hdr, dict) and "error" not in hdr, "the page can talk to the app")

    # a reference with a PDF, opened in the reader
    r = call("/api/items", {"item": {"type": "article-journal", "title": "Trust and loyalty in online retail",
                                     "author": [{"family": "Smith", "given": "Jane"}], "issued": {"date-parts": [[2021]]},
                                     "container-title": "Journal of Retailing", "volume": "97", "page": "1-20"}})
    iid = r["ids"][0]
    pdf = make_pdf(os.path.join(HOME, "paper.pdf"), ["Trust and loyalty in online retail",
                                                    "Trust drives loyalty in online retail.", "The sample size was 300."])
    b = uuid.uuid4().hex
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"paper.pdf\"\r\nContent-Type: application/pdf\r\n\r\n").encode() \
        + pdf + f"\r\n--{b}--\r\n".encode()
    r = call(f"/api/files/{iid}", data=body, ctype=f"multipart/form-data; boundary={b}")
    fid = r["ids"][0]
    got = call(f"/api/file/{fid}?t={TOKEN}")
    check(isinstance(got, bytes) and got[:5] == b"%PDF-", "a PDF is attached and opens in the reader")

    # highlights with tags and a page note
    h = call(f"/api/annotations/{fid}", {"page": 1, "color": "#8CE99A", "text": "Trust drives loyalty in online retail.",
                                        "comment": "key finding", "tags": ["finding", "method"], "rects": [[0.1, 0.1, 0.5, 0.03]]})
    n = call(f"/api/annotations/{fid}", {"kind": "note", "page": 1, "color": "#FFD43B", "comment": "check the sample", "tags": ["todo"]})
    check("error" not in h and "error" not in n, "text highlighted with tags, page note added")
    nb = call("/api/notebook")
    texts = json.dumps(nb)
    check("Trust drives loyalty" in texts and "finding" in texts and "check the sample" in texts, "Notes & Highlights shows them")

    # summaries in Word and PDF (the PDF needs the bundled fpdf2 and fonts)
    secs = [{"ref_html": "Smith, J. (2021). Trust and loyalty in online retail. <i>Journal of Retailing</i>, 97, 1-20.",
             "file": "paper.pdf", "entries": [{"kind": "highlight", "page": 1, "color": "#8CE99A", "text": "Trust drives loyalty",
                                                "comment": "key finding", "tags": ["finding"]},
                                               {"kind": "note", "page": 1, "color": "#FFD43B", "text": "", "comment": "check the sample",
                                                "tags": ["todo"]}],
             "notes": [{"text": "<p>Good <b>paper</b></p>", "tags": ["core"]}]}]
    for fmt in ("docx", "pdf"):
        r = call("/api/summary", {"format": fmt, "sections": secs, "name": "Highlights - Smith 2021"})
        ok = isinstance(r, dict) and os.path.isfile(r.get("path", ""))
        if ok and fmt == "docx":
            ok = "Trust drives loyalty" in zipfile.ZipFile(r["path"]).read("word/document.xml").decode()
        if ok and fmt == "pdf":
            ok = open(r["path"], "rb").read(5) == b"%PDF-" and os.path.getsize(r["path"]) > 2000
        check(ok, f"summary exported as {fmt.upper()}: {r.get('path') if isinstance(r, dict) else r}")

    # a watched folder: a PDF saved there is added with its details
    watch = os.path.join(HOME, "My Papers")
    os.makedirs(os.path.join(watch, "2024"))
    make_pdf(os.path.join(watch, "old.pdf"), ["An older paper that was already here"])
    w = call("/api/pdfwatch", {"action": "add", "path": watch, "sub": True, "existing": False})
    check("error" not in w and w.get("present") == 1, "a folder is watched (the PDF already there is left alone)")
    last = call("/api/events?since=0")["last"]
    make_pdf(os.path.join(watch, "2024", "service innovation.pdf"),
             ["Service innovation and customer satisfaction", "A study of banks in Karachi."])
    t1, ev = time.time(), []
    while time.time() - t1 < 150 and not ev:
        call("/api/pdfwatch/check", {})
        ev = [e for e in call(f"/api/events?since={last}")["events"] if e.get("kind") == "pdf_watch"]
        time.sleep(1)
    check(len(ev) == 1 and ev[0]["status"] == "added" and ev[0]["file"] == "service innovation.pdf",
          f"a new PDF saved in the watched folder was added ({time.time() - t1:.0f} s): {ev}")
    st = call("/api/state")
    titles = json.dumps(st)
    check("Trust and loyalty" in titles and len(call("/api/pdfwatch")["dirs"]) == 1, "the library has the references")

    call("/api/quit", {"all": True})
    for _ in range(50):
        if find_app()[0] is None:
            break
        time.sleep(0.3)
    check(find_app()[0] is None, "Quit closes the app")
    print("SMOKE TEST PASSED", flush=True)
finally:
    if proc.poll() is None:
        proc.kill()
    if out_lines:
        print("---- app output (last lines) ----")
        print(b"".join(out_lines[-30:]).decode(errors="replace"))
    shutil.rmtree(HOME, ignore_errors=True)
