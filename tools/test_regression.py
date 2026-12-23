"""Regression tests for the problems fixed in PolyCite 1.2.4. Run:  python tools/test_regression.py
Each test fails on 1.2.3 and passes on 1.2.4. No internet connection is needed."""
import io
import json
import os
import sys
import tempfile
import threading
import zipfile

tmp = tempfile.mkdtemp()
os.environ["POLYCITE_LIBRARY"] = os.path.join(tmp, "lib")
os.environ["HOME"] = tmp
os.environ["USERPROFILE"] = tmp
os.makedirs(os.path.join(tmp, "Downloads"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from polycite import app as A  # noqa: E402
from polycite import docx as D  # noqa: E402
from polycite import dupes, pdfmeta  # noqa: E402
from polycite import formats as F  # noqa: E402
from polycite import lookup as L  # noqa: E402
from polycite import online as O  # noqa: E402

bad = 0


def T(cond, msg):
    global bad
    print(("PASS " if cond else "FAIL ") + msg)
    bad += 0 if cond else 1


# 1 BibTeX text
b = F.parse_bibtex(r'''@article{a, author={M{\"u}ller, J{\"o}rg and Garc{\'\i}a, Jos{\'e} and {World Health Organization}},
 title={The {\LaTeX} companion and the {\it Nature} of $\lambda$-calculus: \emph{in vivo} {DNA} \& {RNA} at 5\% --- an \oe uvre},
 journal={J. Appl. \& Comput. Math.}, year=2020, month={3}, pages={101--115}, doi={10.1000/xyz--123},
 url={https://example.org/~user/a_b}}''')[0]
T(b["title"] == "The LaTeX companion and the Nature of λ-calculus: in vivo DNA & RNA at 5% — an œuvre", "1 LaTeX commands are read by their whole name: " + b["title"])
T(b["DOI"] == "10.1000/xyz--123" and b["URL"] == "https://example.org/~user/a_b", "1 DOI and link are kept exactly")
T([a.get("family", a.get("literal")) for a in b["author"]] == ["Müller", "García", "World Health Organization"], "1 accents in names, incl. \\'\\i")
T(b["issued"] == {"date-parts": [[2020, 3]]}, "16 numeric BibTeX month is kept")
# 2 key loop
items = [{"type": "article-journal", "title": f"Study number {i}", "author": [{"family": "Smith", "given": "J"}],
          "issued": {"date-parts": [[2020]]}} for i in range(60)]
res = {}
th = threading.Thread(target=lambda: res.setdefault("o", F.write_bibtex(items)), daemon=True)
th.start()
th.join(10)
keys = __import__("re").findall(r"@\w+\{([^,]+),", res.get("o", ""))
T(not th.is_alive() and len(set(keys)) == 60, "2 BibTeX export of 60 same-key references ends, with 60 different keys")
# 3 names
T(F.parse_name("Tyler Bank") == {"family": "Bank", "given": "Tyler"} and F.parse_name("Mary Council").get("family") == "Council"
  and F.parse_name("James Office").get("family") == "Office", "3 people named Bank, Council, Office stay people")
T(all(F.parse_name(x) == {"literal": x} for x in ("World Health Organization", "World Bank", "OECD", "Bank of England",
                                                   "European Central Bank", "Cochrane Collaboration", "American Psychological Association")),
  "3 organisations stay organisations")
T(F.parse_name("María José García López Pérez Ruiz").get("family") == "Ruiz", "3 a long personal name is a person")
T(F.parse_name("Ludwig van Beethoven") == {"family": "van Beethoven", "given": "Ludwig"}, "3 particles")
# 4 PubMed
pm = F.parse_pubmed("PMID- 1\nTI  - A title.\nAU  - Smith JA\nAU  - van der Berg K\nCN  - The Study Group\nJT  - J\nDP  - 2020 Mar 5\n")[0]
T(pm["author"][0] == {"family": "Smith", "given": "J A"} and pm["author"][1]["family"] == "van der Berg"
  and pm["author"][2] == {"literal": "The Study Group"}, "4 PubMed short author names: " + json.dumps(pm["author"]))
T(pm["issued"] == {"date-parts": [[2020, 3, 5]]}, "4 PubMed date")
# 5 DOI records
cr = L.clean_csl({"type": "journal-article", "title": "Research &amp; development in <i>E. coli</i>:\n   a review", "subtitle": ["Part two"],
                  "author": [{"given": "A.", "family": "Smith"}, {"name": "World Health Organization"}], "article-number": "e0123456",
                  "container-title": "PLOS ONE", "volume": "15", "DOI": "10.1371/journal.pone.0123456", "issued": {"date-parts": [[2020, 3, 5]]}})
T(cr.get("page") == "e0123456", "5 article number kept (printed where pages go)")
T(cr["title"] == "Research & development in E. coli: a review: Part two", "5 title cleaned: " + cr["title"])
T(cr["author"][1] == {"literal": "World Health Organization"} and cr["type"] == "article-journal", "5 organisation author kept")
T(L.clean_csl({"type": "monograph", "title": "B"})["type"] == "book" and L.CROSSREF_TYPES["edited-book"] == "book", "19 Crossref books are books")
# 6 merge
m = O.merge([[{"source": "Crossref", "csl": {"type": "paper-conference", "title": "Deep learning", "DOI": "10.1000/conf", "issued": {"date-parts": [[2014]]}}, "cites": 5, "pdf": "javascript:alert(1)", "link": ""}],
             [{"source": "OpenAlex", "csl": {"type": "article-journal", "title": "Deep learning", "DOI": "10.1038/nature14539", "volume": "521", "issued": {"date-parts": [[2015]]}}, "cites": 9, "pdf": "", "link": ""}]])
T(len(m) == 2 and "volume" not in m[0]["csl"], "6 two papers with the same title but different DOIs stay two results")
T(m[0]["pdf"] == "", "6 only web addresses are passed on as links")
m = O.merge([[{"source": "A", "csl": {"title": "Same paper", "DOI": "10.1/x", "issued": {"date-parts": [[2015]]}}, "cites": 1, "pdf": "", "link": ""}],
             [{"source": "B", "csl": {"title": "Same paper", "volume": "3", "issued": {"date-parts": [[2015]]}}, "cites": 2, "pdf": "", "link": ""}]])
T(len(m) == 1 and m[0]["csl"].get("volume") == "3", "6 the same paper from two sources is still merged")
T(O.split_name("World Health Organization") == {"literal": "World Health Organization"} and O.split_name("Wei Zhang")["family"] == "Zhang", "18 organisation authors in online results")
# 13-15 RIS
r = F.parse_ris("TY  - BOOK\nBT  - Title only in BT\nAU  - Smith, John\nPY  - 2001\nER  - \nTY  - EDBOOK\nAU  - Editor, Ann\nTI  - An edited book\nPY  - 2002\nER  - \n"
                "TY  - JOUR\nAU  - Lee, K.\nTI  - An article\nJO  - J\nIS  - 2\nAN  - WOS:000123456\nPY  - 2020\nDA  - 03/05/2020\nER  - \n"
                "TY  - RPRT\nAU  - OECD\nTI  - A report\nIS  - 12\nPY  - 2019\nER  - \n")
T(r[0]["title"] == "Title only in BT" and not r[0].get("container-title"), "13 book title from BT")
T(r[1].get("editor") == [{"family": "Editor", "given": "Ann"}] and not r[1].get("author"), "13 edited book: editors")
T("number" not in r[2] and r[2]["issue"] == "2", "13 accession number is not the issue or report number")
T(r[3].get("number") == "12", "13 report number")
T(F.CSL2RIS["report"] == "RPRT" and F.CSL2RIS["dataset"] == "DATA" and F.CSL2RIS["thesis"] == "THES", "14 export types")
out = F.write_ris([{"type": "article-journal", "title": "T", "issued": {"date-parts": [[2020, 3, 5]]}}])
T("DA  - 2020/03/05/" in out, "14 RIS date written as 2020/03/05/")
T(F.parse_ris(out)[0]["issued"] == {"date-parts": [[2020, 3, 5]]}, "14 RIS date round trip")
for s, want in (("03/05/2020", [2020]), ("25/03/2020", [2020, 3, 25]), ("03/25/2020", [2020, 3, 25]), ("2020-13-45", [2020]),
                ("20200305", [2020, 3, 5]), ("2020-02-30", [2020, 2]), ("5 March 2020", [2020, 3, 5]), ("2020 Mar 5", [2020, 3, 5]),
                ("2020/03/05/", [2020, 3, 5]), ("2020", [2020])):
    T(F.parse_date(s) == {"date-parts": [want]}, f"15 date {s!r} -> {want}")
# 16 BibTeX round trip
src = [{"type": "article-journal", "title": "A study", "author": [{"family": "Müller", "given": "Jörg"}], "editor": [{"literal": "UNESCO Institute"}],
        "container-title": "Nature & Science", "issued": {"date-parts": [[2020, 3, 5]]}, "page": "101-115", "DOI": "10.1000/a_b"}]
back = F.parse_bibtex(F.write_bibtex(src))[0]
T(back["issued"] == src[0]["issued"] and back["editor"] == src[0]["editor"] and back["DOI"] == "10.1000/a_b"
  and back["container-title"] == "Nature & Science", "16 BibTeX round trip keeps day, organisation editor, DOI")
# 17 duplicates
T(dupes.find([{"id": 1, "title": "A long enough title about things", "DOI": "10.1000/ABC", "_meta": {}},
              {"id": 2, "title": "Completely different title of work", "DOI": "https://doi.org/10.1000/abc", "_meta": {}}]) == [[1, 2]], "17 same DOI written differently")
# 20 PDF recognition
text = ("Deep residual things for image work\nA. Author, B. Writer\nAbstract. " + "word " * 80 + "\nReferences\n[1] Other paper. doi:10.1000/other\n"
        "This article: https://doi.org/10.1000/own")
real = {"10.1000/other": {"type": "article-journal", "title": "A completely unrelated article on soil chemistry", "DOI": "10.1000/other"},
        "10.1000/own": {"type": "article-journal", "title": "Deep residual things for image work", "DOI": "10.1000/own"}}
pdfmeta.pdf_text = lambda data: {"text": text, "title": "", "pages": 3}
pdfmeta.by_doi = lambda d: dict(real[d])
T(pdfmeta.recognise(b"")["item"]["DOI"] == "10.1000/own", "20 a cited paper's DOI is not taken for the PDF's own")
# 26 ISBN
T(L.isbn_ok("978-0-306-40615-7") and L.isbn_ok("0-306-40615-2") and not L.isbn_ok("0000000000") and not L.isbn_ok("9780306406158"), "26 ISBN check digit")
# 29 EndNote XML
try:
    F.parse_endnote_xml('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><xml><records><record><titles><title>&a;</title></titles></record></records></xml>')
    T(False, "29 EndNote XML with entity definitions is refused")
except ValueError:
    T(True, "29 EndNote XML with entity definitions is refused")

# ---------------------------------------------------------------- server
c = A.app.test_client()
H0 = {"Host": "127.0.0.1:8790"}
H = dict(H0, **{A.TOKEN_HEADER: A.session_token()})
T(c.get("/api/state", headers=H0).status_code == 403, "10 reading the library without the session secret is refused")
T(c.post("/api/items", json={"item": {"title": "x"}}, headers=H0).status_code == 403, "10 a change without the secret is refused")
T(c.post("/api/items", data='{"item":{"title":"planted"}}', headers=dict(H0, **{"Content-Type": "text/plain"})).status_code == 403, "10 a web form post (no Origin header) is refused")
T(c.post("/api/items", json={"item": {"title": "x"}}, headers=dict(H, Origin="http://localhost:3000")).status_code == 403, "10 another local program's page is refused even with the secret")
T(c.post("/api/items", json={"item": {"title": "x"}}, headers=dict(H, **{"Sec-Fetch-Site": "cross-site"})).status_code == 403, "10 cross-site requests are refused")
T(c.get("/api/state", headers=dict(H, Host="evil.example")).status_code == 403, "10 requests for another host name are refused")
r = c.post("/api/items", json={"item": {"title": "ok", "type": "book"}}, headers=dict(H, Origin="http://127.0.0.1:8790"))
T(r.status_code == 200, "10 PolyCite's own page works")
page = c.get("/", headers=H0)
T(A.session_token() in page.get_data(as_text=True) and "polycite_t=" in page.headers.get("Set-Cookie", ""), "10 the page receives the secret")
T(c.get("/word/taskpane.html", headers=H0).status_code == 200 and A.session_token() in c.get("/word/taskpane.html", headers=H0).get_data(as_text=True), "10 the Word panel receives the secret")
for name, kw in (("a list", dict(data="[1,2]")), ("not JSON", dict(data="{oops")), ("item as text", dict(data='{"item":"abc"}'))):
    r = c.post("/api/items", headers=H, content_type="application/json", **kw)
    T(r.status_code == 400 and "error" in (r.get_json() or {}), f"21 bad request ({name}) -> clear error")
r = c.post("/api/items/trash", headers=H, json={"ids": ["a"]})
T(r.status_code == 400 and r.is_json, "21 ids that are not numbers -> clear error")
# 9 files named in reference files
secret = os.path.join(tmp, "private.txt")
open(secret, "w").write("private")
pdf = os.path.join(tmp, "paper.pdf")
open(pdf, "wb").write(b"%PDF-1.4\n%%EOF")
ris = f"TY  - JOUR\nTI  - Innocent\nAU  - Doe, J\nPY  - 2020\nL1  - {secret}\nL1  - {pdf}\nER  - \n"
ids, _, att = A.import_bytes(ris.encode(), "x.ris")
T(att == 0, "9 a reference file noticed in Downloads or pasted attaches no local files")
ids, _, att = A.import_bytes(ris.encode(), "x.ris", attach=True)
names = [f for _, _, fs in os.walk(A.lib().folder) for f in fs]
T(att == 1 and "paper.pdf" in names and "private.txt" not in names, "9 a file you import yourself attaches its PDF, never other file types")
# 11 save / open
r = c.post("/api/save_text", json={"name": "evil.bat", "content": "x"}, headers=H).get_json()
T(r["path"].endswith("evil.bat.txt"), "11 only text file types are written to Downloads")
os.makedirs(os.path.join(tmp, "Downloads2"))
open(os.path.join(tmp, "Downloads2", "a.txt"), "w").write("x")
T(c.post("/api/open_path", json={"path": os.path.join(tmp, "Downloads2", "a.txt")}, headers=H).status_code == 400, "11 a look-alike folder is not Downloads")
T(c.post("/api/open_path", json={"path": secret}, headers=H).status_code == 400, "11 files PolyCite did not save cannot be opened through it")
try:
    A.open_path(os.path.join(tmp, "x.bat"))
    T(False, "11 program files are never opened")
except ValueError:
    T(True, "11 program files are never opened")
# 12 styles
for old in ("vancouver", "harvard1", "chicago-note-bibliography"):
    T(c.get("/api/style/" + old, headers=H).status_code == 200, f"12 renamed style '{old}' still loads")
idx = {r[0] for r in json.load(open(os.path.join(A.DATA, "styles_index.json"), encoding="utf-8"))}
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
import re  # noqa: E402
for f in ("ui/part2.js", "polycite/static/word/pane.js", "polycite/static/word/format.html"):
    s = open(os.path.join(here, f), encoding="utf-8").read()
    mm = re.search(r"(?:POPULAR|pop|POP)\s*=\s*\[([^\]]+)\]", s)
    lst = re.findall(r'"([a-z0-9\-]+)"', mm.group(1))
    T(all(x in idx for x in lst), f"12 every style in the quick list of {f} exists ({len(lst)})")
# 22 folders
a = c.post("/api/collections", json={"name": "A"}, headers=H).get_json()["id"]
bb = c.post("/api/collections", json={"name": "B", "parent": a}, headers=H).get_json()["id"]
T(c.put(f"/api/collections/{a}", json={"parent": bb}, headers=H).status_code == 400 and c.put(f"/api/collections/{a}", json={"parent": a}, headers=H).status_code == 400, "22 a folder cannot be put inside itself")
T(c.put(f"/api/collections/{bb}", json={"parent": None}, headers=H).status_code == 200, "22 moving a folder to the top still works")
# 7 recognise again
iid = A.lib().add({"type": "article-journal", "title": "My corrected title", "author": [{"family": "Mine", "given": "A"}]}, None, [])
fid = A.lib().add_file(iid, pdf)
pdfmeta.recognise = lambda data: {"item": {"type": "article-journal", "title": "ONLINE TITLE", "author": [{"family": "Other"}], "volume": "7", "DOI": "10.1/x"}, "how": "DOI"}
r = c.post(f"/api/recognise/{iid}", headers=H).get_json()
print(r) if "item" not in r else None
T(r["item"]["title"] == "My corrected title" and r["item"]["author"][0]["family"] == "Mine" and r["item"]["volume"] == "7" and r["item"]["DOI"] == "10.1/x",
  "7 'recognise again' fills empty fields and keeps what you typed")
# 25 year letters
A.lib().add({"type": "article-journal", "title": "The zebra problem", "author": [{"family": "Smith", "given": "J"}], "issued": {"date-parts": [[2020]]}}, None, [])
A.lib().add({"type": "article-journal", "title": "An apple study", "author": [{"family": "Smith", "given": "J"}], "issued": {"date-parts": [[2020]]}}, None, [])
cc = {"author": "Smith", "year": "2020b"}
mt = A._match(cc, A.lib().all_items())
T(len(mt) == 2 and cc.get("suffix") == "b", "25 {Smith, 2020b}: both candidates go to the page, which asks the citation style")
# 28 port
import socket  # noqa: E402
s = socket.socket()
s.bind(("127.0.0.1", 0))
s.listen(1)
busy = s.getsockname()[1]
T(A._free_port(busy) != busy, "28 a busy port is never returned")
s.close()
# attachments outside the library are never served
A.lib()._x("UPDATE attachments SET path=? WHERE id=?", ("../private.txt", fid))
T(A.lib().file_path(fid) is None, "attachment paths that leave the library folder are not followed")

# ---------------------------------------------------------------- Word documents
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def docx_bytes(parts):
    o = io.BytesIO()
    with zipfile.ZipFile(o, "w") as z:
        for n, v in parts.items():
            z.writestr(n, v)
    return o.getvalue()


doc = (f'<w:document {W}><w:body><w:p><w:r><w:t xml:space="preserve">First {{Alpha, 2001}} then a note</w:t></w:r><w:r><w:footnoteReference w:id="1"/></w:r>'
       f'<w:r><w:t xml:space="preserve"> and {{Gam</w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>ma, 20</w:t></w:r><w:r><w:t>03}}. Set {{y : y &gt; 2020}}.</w:t></w:r></w:p><w:sectPr/></w:body></w:document>')
raw = docx_bytes({"word/document.xml": doc,
                  "word/footnotes.xml": f'<w:footnotes {W}><w:footnote w:id="1"><w:p><w:r><w:t>See {{Beta, 2002}}.</w:t></w:r></w:p></w:footnote></w:footnotes>',
                  "word/header1.xml": f'<w:hdr {W}><w:p><w:r><w:t>{{Head, 2004}}</w:t></w:r></w:p></w:hdr>',
                  "word/_rels/document.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>',
                  "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>'})
sc = D.scan(raw)
T([(p["raw"], p["where"]) for p in sc["placeholders"]] == [("{Alpha, 2001}", "text"), ("{Beta, 2002}", "footnote"), ("{Gamma, 2003}", "text"), ("{Head, 2004}", "header or footer")],
  "8/23 placeholders in text, footnote and header are found in reading order; {y : y > 2020} is not a citation")
out = D.write(raw, [{"html": f"({p['cites'][0]['author']}, {p['cites'][0]['year']})", "note": False} for p in sc["placeholders"]], [], {})
z = zipfile.ZipFile(io.BytesIO(out))
plain = lambda n: re.sub(r"<[^>]+>", "", z.read(n).decode())  # noqa: E731
T("See (Beta, 2002)." in plain("word/footnotes.xml") and "(Head, 2004)" in plain("word/header1.xml") and "and (Gamma, 2003)." in plain("word/document.xml"),
  "8 citations are written into the footnote, the header and the text")
out = D.write(raw, [{"html": "Note text.", "note": True} for p in sc["placeholders"]], [], {})
z = zipfile.ZipFile(io.BytesIO(out))
T(re.findall(r'<w:footnote w:id="(\d+)"', z.read("word/footnotes.xml").decode()) == ["1", "2", "3"] and "See Note text.." in plain("word/footnotes.xml"),
  "8 note styles: a citation inside a footnote stays in that footnote; the others get new footnotes")
big = io.BytesIO()
with zipfile.ZipFile(big, "w", zipfile.ZIP_DEFLATED) as zz:
    zz.writestr("word/document.xml", b"<w:t>" + b"a" * 160_000_000 + b"</w:t>")
try:
    D.scan(big.getvalue())
    T(False, "27 a document that unpacks to an unreasonable size is refused")
except ValueError:
    T(True, "27 a document that unpacks to an unreasonable size is refused")

print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
sys.exit(1 if bad else 0)
