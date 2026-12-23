"""Tests for the beta additions: tags on highlights and notes, page notes, the Notes & Highlights data, summaries
(Word and PDF), watched folders for PDFs, and opening a library made by PolyCite 1.2.4. No internet connection is
needed (PDF recognition is replaced by a stand-in).   Run:  python tools/test_beta.py"""
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import zipfile

tmp = tempfile.mkdtemp()
os.environ["POLYCITE_LIBRARY"] = os.path.join(tmp, "lib")
os.environ["HOME"] = os.environ["USERPROFILE"] = tmp
os.makedirs(os.path.join(tmp, "Downloads"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from polycite import app as A  # noqa: E402
from polycite import summary  # noqa: E402
from polycite.store import Library  # noqa: E402

bad = 0


def T(cond, msg):
    global bad
    print(("PASS " if cond else "FAIL ") + msg)
    bad += 0 if cond else 1


def make_pdf(path, title, doi=None, extra=""):
    from fpdf import FPDF
    p = FPDF()
    p.add_page()
    p.set_font("helvetica", size=16)
    p.multi_cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    p.set_font("helvetica", size=11)
    if doi:
        p.multi_cell(0, 8, "https://doi.org/" + doi, new_x="LMARGIN", new_y="NEXT")
    p.multi_cell(0, 8, "Abstract. This study examines things. " + extra, new_x="LMARGIN", new_y="NEXT")
    p.output(path)


# PDF recognition without the internet: the title is the first line; a DOI in the text gives that DOI
def fake_recognise(data):
    from polycite import pdfmeta
    t = pdfmeta.pdf_text(data)["text"]
    import re
    m = re.search(r"10\.\d{4,9}/[^\s]+", t)
    first = t.strip().splitlines()[0] if t.strip() else ""
    if "UNREADABLE" in t:
        return {"item": None, "how": "not recognised"}
    it = {"type": "article-journal", "title": first, "author": [{"family": "Tester", "given": "A."}], "issued": {"date-parts": [[2024]]}}
    if m:
        it["DOI"] = m.group(0)
    return {"item": it, "how": "DOI" if m else "title"}


A.pdfmeta.recognise = fake_recognise
c = A.app.test_client()
H = {"Host": "127.0.0.1:8790", A.TOKEN_HEADER: A.session_token()}
L = A.lib()

# ---------------------------------------------------------------- 1 a library made by PolyCite 1.2.4 opens and is upgraded
old = os.path.join(tmp, "oldlib")
os.makedirs(os.path.join(old, "files", "1"))
OLD_SCHEMA = """
CREATE TABLE items(id INTEGER PRIMARY KEY, data TEXT NOT NULL, added REAL, modified REAL, deleted INTEGER DEFAULT 0, starred INTEGER DEFAULT 0);
CREATE TABLE collections(id INTEGER PRIMARY KEY, name TEXT NOT NULL, parent INTEGER);
CREATE TABLE item_collections(item_id INTEGER, collection_id INTEGER, PRIMARY KEY(item_id, collection_id));
CREATE TABLE tags(item_id INTEGER, tag TEXT, PRIMARY KEY(item_id, tag));
CREATE TABLE notes(id INTEGER PRIMARY KEY, item_id INTEGER, html TEXT, created REAL, modified REAL);
CREATE TABLE attachments(id INTEGER PRIMARY KEY, item_id INTEGER, path TEXT, title TEXT, added REAL);
CREATE TABLE annotations(id INTEGER PRIMARY KEY, attachment_id INTEGER, page INTEGER, color TEXT, text TEXT, comment TEXT, rects TEXT, created REAL);
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);"""
db = sqlite3.connect(os.path.join(old, "library.sqlite"))
db.executescript(OLD_SCHEMA)
db.execute("INSERT INTO items VALUES(1, ?, 1, 1, 0, 0)", (json.dumps({"type": "book", "title": "Old book"}),))
make_pdf(os.path.join(old, "files", "1", "old.pdf"), "Old book")
db.execute("INSERT INTO attachments VALUES(1, 1, ?, 'old.pdf', 1)", (os.path.join("files", "1", "old.pdf"),))
db.execute("INSERT INTO annotations VALUES(1, 1, 2, '#FFE066', 'old text', 'old comment', '[[0.1,0.1,0.2,0.02]]', 1)")
db.execute("INSERT INTO notes VALUES(1, 1, 'old note', 1, 1)")
db.commit()
db.close()
OL = Library(old)
a = OL.annotations(1)
T(a[0]["text"] == "old text" and a[0]["tags"] == [] and a[0]["kind"] == "highlight", "1 highlights of 1.2.4 open, with no tags")
T(OL.notes(1)[0]["html"] == "old note" and OL.notes(1)[0]["tags"] == [], "1 notes of 1.2.4 open")
OL.fill_fingerprints()
T(OL.item_with_file(OL._q("SELECT sha1 FROM attachments")[0]["sha1"]) == 1, "1 files of 1.2.4 get their fingerprint")
OL.close()

# ---------------------------------------------------------------- 2 highlights and page notes with tags
iid = L.add({"type": "article-journal", "title": "Trust in online retail", "author": [{"family": "Smith", "given": "J."}],
             "issued": {"date-parts": [[2020]]}, "DOI": "10.1000/trust.1"})
pdf = os.path.join(tmp, "trust.pdf")
make_pdf(pdf, "Trust in online retail", "10.1000/trust.1")
fid = L.add_file(iid, pdf)
r = c.post(f"/api/annotations/{fid}", json={"page": 1, "color": "#8CE99A", "text": "trust drives loyalty", "comment": "key finding",
                                            "tags": ["finding", " #Trust ", "finding", ""], "rects": [[0.1, 0.2, 0.3, 0.02]]}, headers=H).get_json()
h = r["annotations"][0]
T(h["tags"] == ["finding", "Trust"] and h["comment"] == "key finding", "2 a highlight keeps its tags (cleaned: no #, no repeats)")
r = c.post(f"/api/annotations/{fid}", json={"kind": "note", "page": 1, "color": "#FFD43B", "comment": "check the sample",
                                            "tags": ["todo"], "rects": [[0.9, 0.1, 0, 0]]}, headers=H).get_json()
pn = [x for x in r["annotations"] if x["kind"] == "note"][0]
T(pn["comment"] == "check the sample" and pn["tags"] == ["todo"] and pn["text"] == "", "2 a page note is saved with its tags")
r = c.post(f"/api/annotations/{fid}", json={"id": h["id"], "tags": ["method"]}, headers=H).get_json()
h2 = [x for x in r["annotations"] if x["id"] == h["id"]][0]
T(h2["tags"] == ["method"] and h2["comment"] == "key finding" and h2["color"] == "#8CE99A", "2 changing the tags keeps the comment and colour")
T(c.post("/api/annotations/99999", json={"page": 1}, headers=H).status_code == 404, "2 a highlight for a missing file is refused")
T(c.post(f"/api/annotations/{fid}", json={"id": 99999, "tags": []}, headers=H).status_code == 404, "2 changing a deleted highlight gives a message")
n = c.post("/api/notes", json={"item_id": iid, "html": "<p>Good <b>paper</b></p>", "tags": ["core", "lit review"]}, headers=H).get_json()
T(n["notes"][0]["tags"] == ["core", "lit review"], "2 a note keeps its tags")
n2 = c.post("/api/notes", json={"item_id": iid, "html": "edited", "id": n["id"]}, headers=H).get_json()
T(n2["notes"][0]["tags"] == ["core", "lit review"] and n2["notes"][0]["html"] == "edited", "2 editing a note's text keeps its tags")

# ---------------------------------------------------------------- 3 Notes & Highlights
nb = c.get("/api/notebook", headers=H).get_json()
T(len(nb["annotations"]) == 2 and nb["annotations"][0]["item_id"] == iid and len(nb["notes"]) == 1, "3 the notebook lists highlights, page notes and notes")
c.post("/api/items/trash", json={"ids": [iid]}, headers=H)
T(c.get("/api/notebook", headers=H).get_json()["annotations"] == [], "3 references in the Trash are left out")
c.post("/api/items/trash", json={"ids": [iid], "restore": True}, headers=H)

# ---------------------------------------------------------------- 4 summaries
secs = [{"ref_html": "Smith, J. (2020). Trust in online retail. <i>Journal of Retailing</i>, 96(2).", "file": "trust.pdf",
         "entries": [{"kind": "highlight", "page": 1, "color": "#8CE99A", "text": "trust drives loyalty", "comment": "key", "tags": ["method"]},
                     {"kind": "note", "page": 1, "color": "#FFD43B", "text": "", "comment": "check the sample", "tags": ["todo"]}],
         "notes": [{"text": "<p>Good <b>paper</b></p>", "tags": ["core"]}]}]
for fmt in ("docx", "pdf"):
    r = c.post("/api/summary", json={"format": fmt, "sections": secs, "name": "Highlights - Smith 2020"}, headers=H).get_json()
    T(r["path"].endswith(f"Highlights - Smith 2020.{fmt}") and os.path.isfile(r["path"]) and not r["warning"], f"4 summary saved as {fmt}")
    data = open(r["path"], "rb").read()
    if fmt == "docx":
        doc = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode()
        T("trust drives loyalty" in doc and "#method" in doc and "check the sample" in doc and "Good paper" in doc and "<w:i/>" in doc,
          "4 the Word summary has the reference (italics), highlights, tags, page notes and notes")
    else:
        from pypdf import PdfReader
        txt = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages)
        T("trust drives loyalty" in txt and "#method" in txt and "check the sample" in txt and "Good paper" in txt, "4 the PDF summary has the same content")
r = c.post("/api/summary", json={"format": "pdf", "sections": [dict(secs[0], entries=[{"kind": "highlight", "page": 2, "text": "数据 اعتبار"}])]}, headers=H).get_json()
T(bool(r["warning"]) and "Word" in r["warning"], "4 a PDF with Chinese or Urdu text suggests the Word format")
T(c.post("/api/summary", json={"format": "docx", "sections": []}, headers=H).status_code == 400, "4 an empty summary is refused with a message")
T(summary.note_text("<p>a</p><p>b<br>c</p>") == "a\nb\nc", "4 notes written in HTML become plain lines")

# ---------------------------------------------------------------- 5 watched folders
watch = os.path.join(tmp, "Papers")
os.makedirs(os.path.join(watch, "2024"))
make_pdf(os.path.join(watch, "before.pdf"), "A paper that was there before")
T(c.post("/api/pdfwatch", json={"action": "count", "path": watch}, headers=H).get_json()["pdfs"] == 1, "5 the PDFs already in a folder are counted")
T(c.post("/api/pdfwatch", json={"action": "add", "path": os.path.join(tmp, "nope")}, headers=H).status_code == 400, "5 a missing folder is refused")
T(c.post("/api/pdfwatch", json={"action": "add", "path": L.folder}, headers=H).status_code == 400, "5 the library's own folder cannot be watched")
w = c.post("/api/pdfwatch", json={"action": "add", "path": watch, "sub": True, "existing": False}, headers=H).get_json()
T(len(w["dirs"]) == 1 and w["present"] == 1, "5 a folder is added (only new PDFs)")
T(c.post("/api/pdfwatch", json={"action": "add", "path": watch}, headers=H).status_code == 400, "5 the same folder cannot be added twice")
threading.Thread(target=A._watch_pdfs, daemon=True).start()


def wait_event(kind, n=1, secs=40):
    t0 = time.time()
    while time.time() - t0 < secs:
        ev = [e for e in A.EVENTS if e.get("kind") == kind]
        if len(ev) >= n:
            return ev
        A.PDFW["wake"].set()
        time.sleep(0.3)
    return [e for e in A.EVENTS if e.get("kind") == kind]


before_items = len(L.all_items())
make_pdf(os.path.join(watch, "2024", "new paper.pdf"), "Service innovation and satisfaction", "10.1234/serv.99")
ev = wait_event("pdf_watch", 1)
T(len(ev) == 1 and ev[0]["status"] == "added" and ev[0]["recognised"] and ev[0]["file"] == "new paper.pdf", "5 a PDF saved in a subfolder is added with its details")
new = L.get(ev[0]["ids"][0])
T(new["title"] == "Service innovation and satisfaction" and new["DOI"] == "10.1234/serv.99", "5 the new reference has the PDF's title and DOI")
T(any(f["pdf"] for f in next(d for d in L.all_items() if d["id"] == new["id"])["_meta"]["files"]), "5 the PDF is attached to it")
T(not [e for e in A.EVENTS if e.get("file") == "before.pdf"], "5 the PDF that was there before was left alone (only new PDFs)")
# a PDF whose DOI is already in the library is attached to that reference
make_pdf(os.path.join(watch, "trust again.pdf"), "Trust (author copy)", "10.1000/trust.1", "different file")
ev = wait_event("pdf_watch", 2)
T(len(ev) == 2 and ev[1]["status"] == "attached" and ev[1]["ids"] == [iid], "5 a PDF with a DOI already in the library is attached to that reference")
# the same file again (a copy) is not added twice
shutil.copy(os.path.join(watch, "2024", "new paper.pdf"), os.path.join(watch, "copy of new paper.pdf"))
time.sleep(12)
T(len([e for e in A.EVENTS if e.get("kind") == "pdf_watch"]) == 2, "5 a copy of a PDF already in the library is not added again")
# a PDF that cannot be recognised is still added, named after the file
make_pdf(os.path.join(watch, "scan 2023.pdf"), "UNREADABLE")
ev = wait_event("pdf_watch", 3)
T(len(ev) == 3 and not ev[2]["recognised"] and L.get(ev[2]["ids"][0])["title"] == "scan 2023", "5 an unrecognised PDF is added under its file name, marked for checking")
T(len(L.all_items()) == before_items + 2, "5 exactly two new references (one attached to an existing one, one copy skipped)")
# a file still being written is not taken until its size stops changing
part = os.path.join(watch, "growing.pdf")
with open(part, "wb") as fh:
    fh.write(b"%PDF-1.4\n")
A.PDFW["wake"].set()
time.sleep(1.0)
T(not [e for e in A.EVENTS if e.get("file") == "growing.pdf"], "5 a file that is still arriving is not imported at once")
# files PolyCite saves itself (summaries in a watched Downloads folder) are never imported
c.post("/api/pdfwatch", json={"action": "add", "path": os.path.join(tmp, "Downloads"), "existing": False}, headers=H)
r = c.post("/api/summary", json={"format": "pdf", "sections": secs, "name": "My summary"}, headers=H).get_json()
time.sleep(12)
T(not [e for e in A.EVENTS if e.get("file") == "My summary.pdf"], "5 a summary PolyCite saved in a watched folder is not imported")
# remembered: the watcher restarted (PolyCite closed and opened) does not import the same PDFs again
A.PDFW["seen"] = None
seen = A._pdf_seen()
T(os.path.realpath(os.path.join(watch, "2024", "new paper.pdf")) in seen, "5 what was imported is remembered for the next start")
st = c.get("/api/pdfwatch", headers=H).get_json()
T(st["dirs"][0]["pdfs"] >= 5 and st["on"], "5 the window shows each folder with its number of PDFs")
w = c.post("/api/pdfwatch", json={"action": "on", "on": False}, headers=H).get_json()
T(w["on"] is False, "5 watching can be paused")
w = c.post("/api/pdfwatch", json={"action": "remove", "path": watch}, headers=H).get_json()
T(all(d["path"] != watch for d in w["dirs"]), "5 a folder can be removed")

print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
sys.exit(1 if bad else 0)
