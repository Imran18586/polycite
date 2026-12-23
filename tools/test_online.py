"""Search Online: parsing of Semantic Scholar and OpenAlex answers, merging, errors (no network needed)."""
import io
import json
import os
import sys
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from polycite import online, lookup  # noqa: E402

S2 = {"total": 2, "offset": 0, "data": [
    {"paperId": "a1", "url": "https://www.semanticscholar.org/paper/a1", "title": "A new criterion for assessing discriminant validity in variance-based structural equation modeling",
     "year": 2015, "venue": "Journal of the Academy of Marketing Science", "publicationDate": "2015-01-01", "citationCount": 30000,
     "journal": {"name": "Journal of the Academy of Marketing Science", "volume": "43", "pages": "115 - 135"},
     "externalIds": {"DOI": "10.1007/S11747-014-0403-8", "MAG": "1"}, "publicationTypes": ["JournalArticle"],
     "openAccessPdf": {"url": "https://link.springer.com/content/pdf/10.1007/s11747-014-0403-8.pdf", "status": "HYBRID"},
     "authors": [{"authorId": "1", "name": "J. Henseler"}, {"authorId": "2", "name": "C. Ringle"}, {"authorId": "3", "name": "M. Sarstedt"}]},
    {"paperId": "a2", "title": "Partial least squares path modeling: a preprint", "year": 2021, "venue": "arXiv.org",
     "externalIds": {"ArXiv": "2101.00001"}, "publicationTypes": None, "journal": None, "openAccessPdf": None,
     "authors": [{"name": "Ana van der Berg"}, {"name": "John Smith Jr."}], "citationCount": 3}]}

OA = {"meta": {"count": 2}, "results": [
    {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1007/s11747-014-0403-8",
     "title": "A new criterion for assessing discriminant validity in variance-based structural equation modeling",
     "publication_year": 2015, "publication_date": "2014-08-22", "type": "article", "cited_by_count": 31000,
     "authorships": [{"author": {"display_name": "Jörg Henseler"}}, {"author": {"display_name": "Christian M. Ringle"}}, {"author": {"display_name": "Marko Sarstedt"}}],
     "primary_location": {"source": {"display_name": "Journal of the Academy of Marketing Science", "type": "journal"}},
     "biblio": {"volume": "43", "issue": "1", "first_page": "115", "last_page": "135"},
     "open_access": {"is_oa": True, "oa_url": "https://example.org/oa"}, "best_oa_location": {"pdf_url": None}},
    {"id": "https://openalex.org/W2", "doi": None, "title": "Multivariate data analysis", "publication_year": 2019, "type": "book",
     "authorships": [{"author": {"display_name": "Joseph F. Hair"}}], "primary_location": {"source": {"display_name": "Cengage", "type": "book series", "host_organization_name": "Cengage"}},
     "biblio": {}, "cited_by_count": 90000, "open_access": {"is_oa": False}}]}

CR = {"status": "ok", "message": {"items": [
    {"DOI": "10.1007/S11747-014-0403-8", "title": ["A new criterion for assessing discriminant validity in variance-based structural equation modeling"],
     "author": [{"given": "Jörg", "family": "Henseler"}], "container-title": ["Journal of the Academy of Marketing Science"], "type": "journal-article",
     "issued": {"date-parts": [[2014, 8, 22]]}, "is-referenced-by-count": 29000},
    {"DOI": "10.1108/IJEBR-01-2020-0001", "title": ["SME performance and <i>entrepreneurial</i> orientation"], "type": "journal-article",
     "author": [{"given": "Ana", "family": "Lee"}, {"name": "SME Research Group"}], "container-title": ["International Journal of Entrepreneurial Behavior &amp; Research"],
     "volume": "26", "issue": "5", "page": "1001-1020", "published-print": {"date-parts": [[2020, 6]]}, "is-referenced-by-count": 12},
    {"DOI": "10.1/comp", "title": ["Figure 1"], "type": "component"}]}}

fails = 0


def ok(c, m):
    global fails
    print(("PASS " if c else "FAIL ") + m)
    fails += 0 if c else 1


s2 = online.parse_s2(S2)
c = s2[0]["csl"]
ok(c["DOI"] == "10.1007/s11747-014-0403-8" and c["page"] == "115-135" and c["volume"] == "43", "S2: DOI, pages, volume")
ok(c["author"][0] == {"family": "Henseler", "given": "J."} and c["type"] == "article-journal", "S2: authors, type")
ok(s2[0]["pdf"].endswith(".pdf") and s2[0]["cites"] == 30000, "S2: free PDF and citations")
ok(s2[1]["csl"]["type"] == "article" and s2[1]["csl"]["URL"].endswith("2101.00001"), "S2: arXiv preprint")
ok(s2[1]["csl"]["author"][0] == {"family": "van der Berg", "given": "Ana"}, "names: particles (van der Berg)")
ok(s2[1]["csl"]["author"][1] == {"family": "Smith", "given": "John", "suffix": "Jr."}, "names: suffix Jr.")

oa = online.parse_openalex(OA)
c = oa[0]["csl"]
ok(c["DOI"] == "10.1007/s11747-014-0403-8" and c["page"] == "115-135" and c["issue"] == "1", "OpenAlex: DOI without https://doi.org, pages, issue")
ok(c["author"][1] == {"family": "Ringle", "given": "Christian M."} and c["issued"] == {"date-parts": [[2014, 8, 22]]}, "OpenAlex: names, date")
ok(oa[1]["csl"]["type"] == "book" and oa[1]["csl"].get("publisher") == "Cengage", "OpenAlex: book with publisher")
ok(oa[0]["pdf"] == "https://example.org/oa", "OpenAlex: open-access link")

m = online.merge([s2, oa])
ok(len(m) == 3, "merge: the same paper (DOI differs only in capitals) appears once: %d results" % len(m))
ok(m[0]["source"] == "Semantic Scholar + OpenAlex" and m[0]["cites"] == 31000 and m[0]["csl"]["issue"] == "1", "merge: sources joined, details completed")


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(req, timeout=None, context=None):
    url = req.full_url if hasattr(req, "full_url") else req
    if "semanticscholar" in url:
        if FAKE.get("s2") == 429:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        return FakeResp(json.dumps(S2).encode())
    if "openalex" in url:
        assert "title_and_abstract.search" in url and "select=" in url and "search=" not in url.split("?")[1].split("&")[0]
        if FAKE.get("oa") == 429:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        FAKE["oa_auth"] = req.headers.get("Authorization") if hasattr(req, "headers") else None
        return FakeResp(json.dumps(OA).encode())
    if "crossref" in url:
        assert "query.bibliographic=" in url
        return FakeResp(json.dumps(CR).encode())
    raise urllib.error.URLError("offline")


FAKE = {}
online.urllib.request.urlopen = fake_urlopen
lookup.urllib.request.urlopen = fake_urlopen
online.time.sleep = lambda s: None
cr = online.parse_crossref(CR)
ok(len(cr) == 2 and cr[1]["csl"]["title"] == "SME performance and entrepreneurial orientation", "Crossref: HTML removed from titles, components skipped")
ok(cr[1]["csl"]["container-title"] == "International Journal of Entrepreneurial Behavior & Research", "Crossref: &amp; shown as &")
ok(cr[1]["csl"]["author"][1] == {"literal": "SME Research Group"} and cr[1]["csl"]["issued"] == {"date-parts": [[2020, 6]]} and cr[1]["cites"] == 12, "Crossref: organisation author, date, citations")
res, msgs = online.search("discriminant validity htmt")
ok(len(res) == 4 and not msgs, "search all three: 4 results (Henseler found in all three appears once), no messages")
ok([r for r in res if "Henseler" in json.dumps(r["csl"])][0]["source"] == "Semantic Scholar + OpenAlex + Crossref", "the same paper from three sources is merged")
online.search("x y", keys={"openalex": "KEY123"})
ok(FAKE.get("oa_auth") == "Bearer KEY123", "OpenAlex key sent as a Bearer header")
FAKE["s2"] = 429
res, msgs = online.search("discriminant validity htmt")
ok(len(res) == 3 and msgs and "busy" in msgs[0], "Semantic Scholar busy: OpenAlex and Crossref results (3 papers) still shown, with a message")
FAKE["oa"] = 429
res, msgs = online.search("discriminant validity htmt")
ok(len(res) == 2 and len(msgs) == 2 and "free OpenAlex key" in msgs[1], "Semantic Scholar and OpenAlex both refuse (your case): Crossref still finds papers")
try:
    online.search("x")
    ok(False, "short query refused")
except online.SearchError:
    ok(True, "short query refused")
full = online.complete({"title": "T", "DOI": "10.1/x"})  # doi.org unreachable in the fake: keeps the search record
ok(full == {"title": "T", "DOI": "10.1/x"}, "add offline: the search record is kept")
ok(online.identifiers("10.1007/s11747-014-0403-8") == ["10.1007/s11747-014-0403-8"], "a DOI is recognised")
ok(online.identifiers("https://doi.org/10.1234/a 978-1-5443-9640-8, 31234567") == ["https://doi.org/10.1234/a", "978-1-5443-9640-8", "31234567"], "several identifiers on one line (DOI URL, ISBN, PMID)")
ok(online.identifiers("10.1234/a\n10.5678/b") == ["10.1234/a", "10.5678/b"], "one identifier per line")
ok(online.identifiers("978 1 5443 9640 8") == ["978 1 5443 9640 8"], "an ISBN with spaces")
ok(online.identifiers("SME performance 2020") == [] and online.identifiers("discriminant validity") == [], "ordinary searches are searched")
DOIREC = {"type": "article-journal", "title": "A new criterion", "DOI": "10.1007/s11747-014-0403-8", "author": [{"family": "Henseler", "given": "Jörg"}]}
online.lookup.lookup = lambda t: {"kind": "doi", "items": [DOIREC]} if t.startswith("10.1007") else (_ for _ in ()).throw(LookupError("The DOI " + t + " was not found."))
res, msgs = online.search("10.1007/s11747-014-0403-8 10.9999/missing")
ok(len(res) == 1 and res[0]["source"] == "DOI" and res[0]["exact"] and msgs and "not found" in msgs[0], "identifiers fetched directly; a wrong one is reported")
print("ALL PASSED" if not fails else f"{fails} FAILED")
