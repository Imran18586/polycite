"""The reference library: one SQLite file plus a folder of attached files, inside Documents/PolyCite.

References are stored as CSL-JSON (the Citation Style Language data format used by Zotero, Mendeley and citeproc),
so every citation style can format them directly.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import unicodedata
from typing import Any, Dict, Iterable, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, data TEXT NOT NULL, added REAL, modified REAL,
                                 deleted INTEGER DEFAULT 0, starred INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS collections(id INTEGER PRIMARY KEY, name TEXT NOT NULL, parent INTEGER);
CREATE TABLE IF NOT EXISTS item_collections(item_id INTEGER, collection_id INTEGER, PRIMARY KEY(item_id, collection_id));
CREATE TABLE IF NOT EXISTS tags(item_id INTEGER, tag TEXT, PRIMARY KEY(item_id, tag));
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, item_id INTEGER, html TEXT, created REAL, modified REAL);
CREATE TABLE IF NOT EXISTS attachments(id INTEGER PRIMARY KEY, item_id INTEGER, path TEXT, title TEXT, added REAL);
CREATE TABLE IF NOT EXISTS annotations(id INTEGER PRIMARY KEY, attachment_id INTEGER, page INTEGER, color TEXT,
                                       text TEXT, comment TEXT, rects TEXT, created REAL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""

TYPES = {  # CSL types offered in the editor, with readable names
    "article-journal": "Journal article", "book": "Book", "chapter": "Book chapter",
    "paper-conference": "Conference paper", "thesis": "Thesis", "report": "Report", "webpage": "Web page",
    "article-newspaper": "Newspaper article", "article-magazine": "Magazine article", "dataset": "Dataset",
    "manuscript": "Manuscript / preprint", "legislation": "Law / legislation", "legal_case": "Legal case",
    "patent": "Patent", "motion_picture": "Film / video", "software": "Software", "standard": "Standard",
    "entry-encyclopedia": "Encyclopedia entry", "entry-dictionary": "Dictionary entry", "speech": "Presentation",
    "interview": "Interview", "personal_communication": "Personal communication", "post": "Online post",
    "review": "Review", "document": "Other document",
}


def sha1_file(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def default_dir() -> str:
    home = os.path.expanduser("~")
    docs = os.path.join(home, "Documents")
    return os.path.join(docs if os.path.isdir(docs) else home, "PolyCite")


def fold(s: str) -> str:
    """Lower-case text without accents or punctuation, for searching and matching."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def year_of(d: Dict[str, Any]) -> str:
    try:
        return str(d["issued"]["date-parts"][0][0])
    except (KeyError, IndexError, TypeError):
        lit = (d.get("issued") or {}).get("literal", "") if isinstance(d.get("issued"), dict) else ""
        m = re.search(r"\d{4}", lit or "")
        return m.group(0) if m else ""


def clean_item(d: Dict[str, Any]) -> Dict[str, Any]:
    """Removes empty fields and fields that belong to the library rather than the reference."""
    out = {}
    for k, v in d.items():
        if k in ("id", "_meta") or v in (None, "", [], {}):
            continue
        if k in ("author", "editor", "translator", "container-author", "collection-editor", "director", "interviewer",
                 "recipient", "reviewed-author", "composer"):
            v = [{a: b for a, b in n.items() if b not in (None, "")} for n in v if isinstance(n, dict)]
            v = [n for n in v if n]
            if not v:
                continue
        out[k] = v
    out.setdefault("type", "article-journal")
    return out


class Library:
    def __init__(self, folder: Optional[str] = None):
        self.folder = folder or default_dir()
        os.makedirs(os.path.join(self.folder, "files"), exist_ok=True)
        self.path = os.path.join(self.folder, "library.sqlite")
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.execute("PRAGMA journal_mode=WAL")
        self._upgrade()
        self.db.commit()

    def _upgrade(self) -> None:
        """Columns added in the beta (an older library gains them on first use; nothing is removed or changed):
        tags on highlights and notes, page notes (kind 'note'), and a fingerprint (SHA-1) of every attached file."""
        def cols(t):
            return {r[1] for r in self.db.execute(f"PRAGMA table_info({t})").fetchall()}
        add = {"annotations": [("tags", "TEXT DEFAULT '[]'"), ("kind", "TEXT DEFAULT 'highlight'"), ("modified", "REAL")],
               "notes": [("tags", "TEXT DEFAULT '[]'")],
               "attachments": [("sha1", "TEXT")]}
        for t, new in add.items():
            have = cols(t)
            for c, decl in new:
                if c not in have:
                    self.db.execute(f"ALTER TABLE {t} ADD COLUMN {c} {decl}")
        self.db.execute("CREATE INDEX IF NOT EXISTS att_sha1 ON attachments(sha1)")

    # ------------------------------------------------------------------ helpers
    def _q(self, sql: str, args: Iterable = ()) -> List[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, tuple(args)).fetchall()

    def _x(self, sql: str, args: Iterable = ()) -> int:
        # Roll back failed writes before another request (especially a backup) uses this connection.
        with self.lock, self.db:
            return self.db.execute(sql, tuple(args)).lastrowid

    def setting(self, key: str, default=None):
        r = self._q("SELECT value FROM settings WHERE key=?", (key,))
        return json.loads(r[0]["value"]) if r else default

    def set_setting(self, key: str, value) -> None:
        self._x("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, json.dumps(value)))

    # ------------------------------------------------------------------ items
    def add(self, data: Dict[str, Any], collection: Optional[int] = None, tags: Iterable[str] = ()) -> int:
        now = time.time()
        iid = self._x("INSERT INTO items(data,added,modified) VALUES(?,?,?)", (json.dumps(clean_item(data)), now, now))
        if collection:
            self._x("INSERT OR IGNORE INTO item_collections VALUES(?,?)", (iid, collection))
        for t in tags:
            if str(t).strip():
                self._x("INSERT OR IGNORE INTO tags VALUES(?,?)", (iid, str(t).strip()))
        return iid

    def update(self, iid: int, data: Dict[str, Any]) -> None:
        self._x("UPDATE items SET data=?, modified=? WHERE id=?", (json.dumps(clean_item(data)), time.time(), iid))

    def get(self, iid: int) -> Optional[Dict[str, Any]]:
        r = self._q("SELECT * FROM items WHERE id=?", (iid,))
        return self._full(r[0]) if r else None

    def _full(self, row) -> Dict[str, Any]:
        d = json.loads(row["data"])
        d["id"] = row["id"]
        d["_meta"] = {"added": row["added"], "modified": row["modified"], "deleted": bool(row["deleted"]),
                      "starred": bool(row["starred"])}
        return d

    def all_items(self) -> List[Dict[str, Any]]:
        items = {r["id"]: self._full(r) for r in self._q("SELECT * FROM items ORDER BY id")}
        for r in self._q("SELECT item_id, collection_id FROM item_collections"):
            if r["item_id"] in items:
                items[r["item_id"]]["_meta"].setdefault("collections", []).append(r["collection_id"])
        for r in self._q("SELECT item_id, tag FROM tags ORDER BY tag"):
            if r["item_id"] in items:
                items[r["item_id"]]["_meta"].setdefault("tags", []).append(r["tag"])
        for r in self._q("SELECT item_id, COUNT(*) n FROM notes GROUP BY item_id"):
            if r["item_id"] in items:
                items[r["item_id"]]["_meta"]["notes"] = r["n"]
        for r in self._q("SELECT item_id, id, title, path FROM attachments ORDER BY id"):
            if r["item_id"] in items:
                items[r["item_id"]]["_meta"].setdefault("files", []).append(
                    {"id": r["id"], "title": r["title"], "pdf": r["path"].lower().endswith(".pdf")})
        return list(items.values())

    def trash(self, ids: Iterable[int], restore: bool = False) -> None:
        for i in ids:
            self._x("UPDATE items SET deleted=? WHERE id=?", (0 if restore else 1, i))

    def purge(self, ids: Iterable[int]) -> None:
        for i in ids:
            for a in self._q("SELECT id FROM attachments WHERE item_id=?", (i,)):
                self.remove_file(a["id"])
            for t in ("item_collections", "tags", "notes"):
                self._x(f"DELETE FROM {t} WHERE item_id=?", (i,))
            self._x("DELETE FROM items WHERE id=?", (i,))

    def empty_trash(self) -> int:
        ids = [r["id"] for r in self._q("SELECT id FROM items WHERE deleted=1")]
        self.purge(ids)
        return len(ids)

    def star(self, iid: int, on: bool) -> None:
        self._x("UPDATE items SET starred=? WHERE id=?", (1 if on else 0, iid))

    # ------------------------------------------------------------------ collections and tags
    def collections(self) -> List[Dict[str, Any]]:
        return [dict(r) for r in self._q("SELECT * FROM collections ORDER BY name COLLATE NOCASE")]

    def add_collection(self, name: str, parent: Optional[int] = None) -> int:
        return self._x("INSERT INTO collections(name,parent) VALUES(?,?)", (name.strip() or "New folder", parent))

    def rename_collection(self, cid: int, name: str) -> None:
        self._x("UPDATE collections SET name=? WHERE id=?", (name.strip(), cid))

    def delete_collection(self, cid: int) -> None:
        for c in self._q("SELECT id FROM collections WHERE parent=?", (cid,)):
            self.delete_collection(c["id"])
        self._x("DELETE FROM item_collections WHERE collection_id=?", (cid,))
        self._x("DELETE FROM collections WHERE id=?", (cid,))

    def file_into(self, ids: Iterable[int], cid: int, remove: bool = False) -> None:
        for i in ids:
            if remove:
                self._x("DELETE FROM item_collections WHERE item_id=? AND collection_id=?", (i, cid))
            else:
                self._x("INSERT OR IGNORE INTO item_collections VALUES(?,?)", (i, cid))

    def set_tags(self, iid: int, tags: Iterable[str]) -> None:
        self._x("DELETE FROM tags WHERE item_id=?", (iid,))
        for t in {str(t).strip() for t in tags if str(t).strip()}:
            self._x("INSERT OR IGNORE INTO tags VALUES(?,?)", (iid, t))

    def add_tag(self, ids: Iterable[int], tag: str) -> None:
        for i in ids:
            self._x("INSERT OR IGNORE INTO tags VALUES(?,?)", (i, tag.strip()))

    def rename_tag(self, old: str, new: str) -> None:
        for r in self._q("SELECT item_id FROM tags WHERE tag=?", (old,)):
            self._x("INSERT OR IGNORE INTO tags VALUES(?,?)", (r["item_id"], new.strip()))
        self._x("DELETE FROM tags WHERE tag=?", (old,))

    def delete_tag(self, tag: str) -> None:
        self._x("DELETE FROM tags WHERE tag=?", (tag,))

    # ------------------------------------------------------------------ notes
    @staticmethod
    def _tags(v) -> List[str]:
        try:
            t = json.loads(v) if isinstance(v, str) else (v or [])
        except ValueError:
            t = []
        out = []
        for x in t if isinstance(t, list) else []:
            x = re.sub(r"\s+", " ", str(x)).strip().lstrip("#")[:60]
            if x and x.lower() not in {o.lower() for o in out}:
                out.append(x)
        return out[:30]

    def notes(self, iid: int) -> List[Dict[str, Any]]:
        out = []
        for r in self._q("SELECT * FROM notes WHERE item_id=? ORDER BY created", (iid,)):
            d = dict(r)
            d["tags"] = self._tags(d.get("tags"))
            out.append(d)
        return out

    def save_note(self, iid: int, html: str, nid: Optional[int] = None, tags: Optional[Iterable[str]] = None) -> int:
        now = time.time()
        if nid:
            if tags is None:
                self._x("UPDATE notes SET html=?, modified=? WHERE id=?", (html, now, nid))
            else:
                self._x("UPDATE notes SET html=?, modified=?, tags=? WHERE id=?", (html, now, json.dumps(self._tags(list(tags))), nid))
            return nid
        return self._x("INSERT INTO notes(item_id,html,created,modified,tags) VALUES(?,?,?,?,?)",
                       (iid, html, now, now, json.dumps(self._tags(list(tags or [])))))

    def delete_note(self, nid: int) -> None:
        self._x("DELETE FROM notes WHERE id=?", (nid,))

    # ------------------------------------------------------------------ files
    def add_file(self, iid: int, src_path: str, title: Optional[str] = None, move: bool = False) -> int:
        name = os.path.basename(src_path)
        dest_dir = os.path.join(self.folder, "files", str(iid))
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, name)
        base, ext = os.path.splitext(name)
        k = 2
        while os.path.exists(dest):
            dest = os.path.join(dest_dir, f"{base}-{k}{ext}")
            k += 1
        (shutil.move if move else shutil.copy2)(src_path, dest)
        rel = os.path.relpath(dest, self.folder)
        return self._x("INSERT INTO attachments(item_id,path,title,added,sha1) VALUES(?,?,?,?,?)",
                       (iid, rel, title or name, time.time(), sha1_file(dest)))

    def fill_fingerprints(self) -> None:
        """Files attached before the beta get their fingerprint (once), so watched folders never import them twice."""
        for r in self._q("SELECT id FROM attachments WHERE sha1 IS NULL OR sha1=''"):
            p = self.file_path(r["id"])
            if p and os.path.exists(p):
                self._x("UPDATE attachments SET sha1=? WHERE id=?", (sha1_file(p), r["id"]))

    def item_with_file(self, sha1: str) -> Optional[int]:
        """The reference (not in the Trash) that already has this exact file, if any."""
        r = self._q("SELECT a.item_id FROM attachments a JOIN items i ON i.id=a.item_id WHERE a.sha1=? AND i.deleted=0 LIMIT 1", (sha1,))
        return r[0]["item_id"] if r else None

    def add_file_bytes(self, iid: int, name: str, data: bytes) -> int:
        tmp_dir = os.path.join(self.folder, "files", "_incoming")
        os.makedirs(tmp_dir, exist_ok=True)
        safe = re.sub(r'[\\/:*?"<>|]+', "_", os.path.basename(name)) or "file.pdf"
        p = os.path.join(tmp_dir, safe)
        with open(p, "wb") as f:
            f.write(data)
        return self.add_file(iid, p, move=True)

    def file_path(self, fid: int) -> Optional[str]:
        r = self._q("SELECT path FROM attachments WHERE id=?", (fid,))
        if not r:
            return None
        # attachments live inside the library folder; a path that leads elsewhere (possible in a hand-made
        # backup file) is never followed
        p = os.path.realpath(os.path.join(self.folder, str(r[0]["path"])))
        root = os.path.realpath(self.folder)
        try:
            return p if os.path.commonpath([p, root]) == root else None
        except ValueError:
            return None

    def file_row(self, fid: int):
        r = self._q("SELECT * FROM attachments WHERE id=?", (fid,))
        return dict(r[0]) if r else None

    def remove_file(self, fid: int) -> None:
        p = self.file_path(fid)
        if p and os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass
        self._x("DELETE FROM annotations WHERE attachment_id=?", (fid,))
        self._x("DELETE FROM attachments WHERE id=?", (fid,))

    # ------------------------------------------------------------------ annotations (PDF highlights)
    def _ann(self, r) -> Dict[str, Any]:
        d = dict(r)
        d["rects"] = json.loads(d["rects"] or "[]")
        d["tags"] = self._tags(d.get("tags"))
        d["kind"] = d.get("kind") or "highlight"
        return d

    def annotations(self, fid: int) -> List[Dict[str, Any]]:
        return [self._ann(r) for r in self._q("SELECT * FROM annotations WHERE attachment_id=? ORDER BY page, id", (fid,))]

    def save_annotation(self, fid: int, a: Dict[str, Any]) -> int:
        """A highlight (text + rectangles) or a page note (kind 'note': one point, comment only), with tags."""
        now = time.time()
        if a.get("id"):
            old = self._q("SELECT * FROM annotations WHERE id=? AND attachment_id=?", (a["id"], fid))
            if not old:
                raise ValueError("This highlight no longer exists.")
            o = dict(old[0])
            tags = self._tags(a["tags"]) if "tags" in a else self._tags(o.get("tags"))
            self._x("UPDATE annotations SET color=?, comment=?, tags=?, modified=? WHERE id=?",
                    (a.get("color") or o["color"], a.get("comment", o["comment"]), json.dumps(tags), now, a["id"]))
            return a["id"]
        kind = "note" if a.get("kind") == "note" else "highlight"
        return self._x("INSERT INTO annotations(attachment_id,page,color,text,comment,rects,created,tags,kind,modified) "
                       "VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (fid, int(a.get("page", 1)), a.get("color", "#FFE066"), a.get("text", ""), a.get("comment", ""),
                        json.dumps(a.get("rects", [])), now, json.dumps(self._tags(a.get("tags") or [])), kind, now))

    def all_annotations(self) -> List[Dict[str, Any]]:
        """Every highlight and page note of the library (references in the Trash left out), with its reference and file."""
        rows = self._q("SELECT n.*, a.item_id, a.title AS file_title FROM annotations n JOIN attachments a ON a.id=n.attachment_id "
                       "JOIN items i ON i.id=a.item_id WHERE i.deleted=0 ORDER BY a.item_id, n.attachment_id, n.page, n.id")
        return [self._ann(r) for r in rows]

    def all_notes(self) -> List[Dict[str, Any]]:
        out = []
        for r in self._q("SELECT n.* FROM notes n JOIN items i ON i.id=n.item_id WHERE i.deleted=0 ORDER BY n.item_id, n.created"):
            d = dict(r)
            d["tags"] = self._tags(d.get("tags"))
            out.append(d)
        return out

    def delete_annotation(self, aid: int) -> None:
        self._x("DELETE FROM annotations WHERE id=?", (aid,))

    # ------------------------------------------------------------------ merge (duplicates)
    def merge(self, keep: int, others: Iterable[int], data: Optional[Dict[str, Any]] = None) -> None:
        if data:
            self.update(keep, data)
        for o in others:
            if o == keep:
                continue
            for t in ("item_collections", "tags"):
                for r in self._q(f"SELECT * FROM {t} WHERE item_id=?", (o,)):
                    vals = list(dict(r).values())
                    self._x(f"INSERT OR IGNORE INTO {t} VALUES(?,?)", [keep] + vals[1:])
            self._x("UPDATE notes SET item_id=? WHERE item_id=?", (keep, o))
            for a in self._q("SELECT id, path FROM attachments WHERE item_id=?", (o,)):
                self._x("UPDATE attachments SET item_id=? WHERE id=?", (keep, a["id"]))
            for t in ("item_collections", "tags"):
                self._x(f"DELETE FROM {t} WHERE item_id=?", (o,))
            self._x("DELETE FROM items WHERE id=?", (o,))

    # ------------------------------------------------------------------ backup
    def close(self) -> None:
        with self.lock:
            try:
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass
            self.db.close()

    @staticmethod
    def check_backup(zip_path: str) -> int:
        """Validate a backup ZIP made by backup(); return its number of references."""
        import tempfile
        import zipfile
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
            if "library.sqlite" not in names:
                raise ValueError("This ZIP is not a PolyCite backup (library.sqlite is missing).")
            for n in names:
                if n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/") or ":" in n:
                    raise ValueError("This backup contains unsafe file names.")
            with tempfile.TemporaryDirectory() as td:
                p = os.path.join(td, "x.sqlite")
                with open(p, "wb") as f:
                    f.write(z.read("library.sqlite"))
                con = sqlite3.connect(p)
                try:
                    n = con.execute("SELECT COUNT(*) FROM items WHERE deleted=0").fetchone()[0]
                except sqlite3.Error:
                    raise ValueError("The library in this backup cannot be read.") from None
                finally:
                    con.close()
        return n

    def backup(self, dest_zip: str) -> str:
        """Create a consistent snapshot, strip API keys, then publish the verified ZIP atomically."""
        import tempfile
        import zipfile
        from pathlib import Path
        dest = Path(dest_zip).resolve()
        root = Path(self.folder).resolve()
        if dest.is_relative_to(root):
            raise ValueError("Choose a location outside the library for a backup.")
        with self.lock, tempfile.TemporaryDirectory(dir=dest.parent) as td:
            snapshot = Path(td) / "library.sqlite"
            con = sqlite3.connect(snapshot)
            try:
                self.db.backup(con)
                con.execute("PRAGMA secure_delete=ON")
                con.execute("DELETE FROM settings WHERE key='online_keys'")
                con.commit()
                con.execute("VACUUM")
            finally:
                con.close()
            temp = Path(td) / "backup.zip"
            with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(snapshot, "library.sqlite")
                for file in (root / "files").rglob("*"):
                    if file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(root):
                        z.write(file, file.relative_to(root))
            self.check_backup(str(temp))
            with zipfile.ZipFile(temp) as z:
                if z.testzip():
                    raise ValueError("The backup failed verification. Please retry.")
            os.replace(temp, dest)
        return dest_zip
