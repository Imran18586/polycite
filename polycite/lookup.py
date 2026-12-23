"""Finding reference details online from a DOI, ISBN, PubMed ID, arXiv ID or a title.

Sources: doi.org (Crossref, DataCite, mEDRA metadata in CSL-JSON), Crossref search, Open Library and Google Books
(ISBN), NCBI PubMed, arXiv. Only the identifier you type is sent; nothing from your library is uploaded.
"""
from __future__ import annotations

import html
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

from .formats import norm_doi, parse_date, parse_name

UA = "PolyCite/1.0 (reference manager; https://www.acpublishers.com/polycite/)"
TIMEOUT = 20


def _ctx():
    try:
        import certifi  # noqa: F401
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _get(url: str, accept: str = "application/json") -> bytes:
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ctx()) as r:
            return r.read()
    except ssl.SSLError:
        # some institutional networks intercept HTTPS; fall back to the operating system's default context
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read()


def tidy(s: Any) -> str:
    """Text from an online record as plain text: tags removed, &amp; and other HTML codes turned into the
    characters they stand for, line breaks and runs of spaces turned into one space."""
    s = re.sub(r"<[^>]+>", "", str(s or ""))
    for _ in range(2):  # some records are escaped twice (&amp;amp;)
        s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def isbn_ok(code: str) -> bool:
    """True when the check digit of a 10- or 13-digit ISBN is right."""
    c = re.sub(r"[^0-9Xx]", "", code or "").upper()
    if len(c) == 10 and re.fullmatch(r"\d{9}[\dX]", c):
        return sum((10 - i) * (10 if ch == "X" else int(ch)) for i, ch in enumerate(c)) % 11 == 0 and c != "0" * 10
    if len(c) == 13 and c.isdigit():
        return sum(int(ch) * (1 if i % 2 == 0 else 3) for i, ch in enumerate(c)) % 10 == 0
    return False


CROSSREF_TYPES = {"journal-article": "article-journal", "book-chapter": "chapter", "book-section": "chapter",
                  "book-part": "chapter", "proceedings-article": "paper-conference", "book": "book",
                  "monograph": "book", "edited-book": "book", "reference-book": "book", "book-set": "book",
                  "book-series": "book", "proceedings": "book", "posted-content": "manuscript",
                  "dissertation": "thesis", "report": "report", "report-component": "report",
                  "standard": "standard", "dataset": "dataset", "database": "dataset",
                  "reference-entry": "entry-encyclopedia", "peer-review": "review"}


def classify(q: str) -> str:
    s = q.strip()
    if re.search(r"10\.\d{4,9}/\S+", s):
        return "doi"
    if re.fullmatch(r"(arxiv:)?\s*\d{4}\.\d{4,5}(v\d+)?", s, re.I) or "arxiv.org/" in s:
        return "arxiv"
    digits = re.sub(r"[\s-]", "", s)
    if re.fullmatch(r"(97[89])?\d{9}[\dXx]", digits) and len(digits) in (10, 13):
        return "isbn"
    if re.fullmatch(r"(pmid:?\s*)?\d{5,9}", s, re.I):
        return "pmid"
    return "title"


def clean_csl(d: Dict[str, Any]) -> Dict[str, Any]:
    keep = {"type", "title", "author", "editor", "container-title", "container-title-short", "issued", "volume", "issue",
            "page", "publisher", "publisher-place", "DOI", "URL", "ISSN", "ISBN", "abstract", "language", "edition",
            "collection-title", "number", "genre", "PMID", "PMCID", "event-title", "translator", "accessed"}
    out = {k: v for k, v in d.items() if k in keep and v not in (None, "", [])}
    # journals without page numbers (PLOS, MDPI, Frontiers...) identify an article by its article number, which
    # citation styles print in place of the pages
    art = d.get("article-number")
    if art and not out.get("page"):
        out["page"] = str(art).strip()
    sub = d.get("subtitle")
    sub = sub[0] if isinstance(sub, list) and sub else sub if isinstance(sub, str) else ""
    for k in ("container-title", "ISSN", "ISBN", "title", "container-title-short", "collection-title"):
        if isinstance(out.get(k), list):
            out[k] = out[k][0] if out[k] else ""
    for k in ("issued", "accessed"):
        v = out.get(k)
        if isinstance(v, dict) and v.get("date-parts"):
            dp = [[int(x) for x in v["date-parts"][0] if x is not None and str(x).strip() not in ("",)]]
            out[k] = {"date-parts": dp} if dp[0] else {}
    for k in ("author", "editor", "translator"):
        if k in out:
            names = []
            for n in out[k]:
                if not isinstance(n, dict):
                    continue
                m = {a: tidy(b) for a, b in n.items() if a in ("family", "given", "literal", "suffix",
                                                               "non-dropping-particle", "dropping-particle") and b}
                if not m and n.get("name"):  # organisations are sent as {"name": ...}
                    m = {"literal": tidy(n["name"])}
                if m:
                    names.append(m)
            if names:
                out[k] = names
            else:
                del out[k]
    if out.get("abstract"):
        out["abstract"] = re.sub(r"<[^>]+>", "", out["abstract"]).strip()
        out["abstract"] = re.sub(r"^(Abstract|ABSTRACT)\s*", "", out["abstract"])
        out["abstract"] = tidy(out["abstract"])
    for k in ("title", "container-title", "container-title-short", "collection-title", "publisher", "publisher-place",
              "event-title", "genre"):
        if isinstance(out.get(k), str):
            out[k] = tidy(out[k])
    sub = tidy(sub)
    if sub and out.get("title") and sub.lower() not in out["title"].lower():
        out["title"] = out["title"].rstrip(":") + ": " + sub
    out["type"] = CROSSREF_TYPES.get(out.get("type"), out.get("type"))
    if out.get("DOI"):
        out["DOI"] = norm_doi(out["DOI"])
    return out


def by_doi(doi: str) -> Dict[str, Any]:
    doi = norm_doi(re.search(r"10\.\d{4,9}/\S+", doi).group(0))
    try:
        raw = _get("https://doi.org/" + urllib.parse.quote(doi, safe="/:;()"), "application/vnd.citationstyles.csl+json")
        d = json.loads(raw)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise LookupError(f"The DOI {doi} was not found. Check it for typing errors.")
        raise
    d = clean_csl(d)
    d.setdefault("DOI", doi)
    return d


def by_isbn(isbn: str) -> Dict[str, Any]:
    code = re.sub(r"[^\dXx]", "", isbn)
    if not isbn_ok(code):
        raise LookupError(f"{isbn} is not a valid ISBN: its check digit does not fit. Check it for typing errors.")
    try:
        j = json.loads(_get(f"https://openlibrary.org/api/books?bibkeys=ISBN:{code}&format=json&jscmd=data"))
        b = j.get(f"ISBN:{code}")
    except Exception:
        b = None
    if b:
        it: Dict[str, Any] = {"type": "book", "title": b.get("title", "") + (": " + b["subtitle"] if b.get("subtitle") else ""),
                              "author": [parse_name_fl(a["name"]) for a in b.get("authors", [])],
                              "ISBN": code}
        if b.get("publish_date"):
            it["issued"] = parse_date(b["publish_date"])
        if b.get("publishers"):
            it["publisher"] = b["publishers"][0]["name"]
        if b.get("publish_places"):
            it["publisher-place"] = b["publish_places"][0]["name"]
        if b.get("number_of_pages"):
            it["number-of-pages"] = str(b["number_of_pages"])
        return {k: v for k, v in it.items() if v}
    j = json.loads(_get(f"https://www.googleapis.com/books/v1/volumes?q=isbn:{code}"))
    if not j.get("items"):
        raise LookupError(f"No book with ISBN {isbn} was found.")
    v = j["items"][0]["volumeInfo"]
    it = {"type": "book", "title": v.get("title", "") + (": " + v["subtitle"] if v.get("subtitle") else ""),
          "author": [parse_name_fl(a) for a in v.get("authors", [])], "ISBN": code,
          "publisher": v.get("publisher", ""), "issued": parse_date(v.get("publishedDate", "")),
          "abstract": v.get("description", ""), "language": v.get("language", "")}
    return {k: x for k, x in it.items() if x}


def parse_name_fl(s: str) -> Dict[str, str]:
    from .formats import _first_last
    return parse_name(s) if "," in s else _first_last(s.strip())


def by_pmid(pmid: str) -> Dict[str, Any]:
    pid = re.sub(r"\D", "", pmid)
    raw = _get(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={pid}&retmode=xml",
               "application/xml")
    root = ET.fromstring(raw)
    art = root.find(".//PubmedArticle/MedlineCitation/Article")
    if art is None:
        raise LookupError(f"PubMed ID {pid} was not found.")
    t = lambda e: re.sub(r"\s+", " ", "".join(e.itertext())).strip() if e is not None else ""  # noqa: E731
    it: Dict[str, Any] = {"type": "article-journal", "title": t(art.find("ArticleTitle")).rstrip("."), "PMID": pid}
    au = []
    for a in art.findall("AuthorList/Author"):
        if a.find("CollectiveName") is not None:
            au.append({"literal": t(a.find("CollectiveName"))})
        else:
            au.append({"family": t(a.find("LastName")), "given": t(a.find("ForeName")) or t(a.find("Initials"))})
    it["author"] = au
    j = art.find("Journal")
    it["container-title"] = t(j.find("Title"))
    it["container-title-short"] = t(j.find("ISOAbbreviation"))
    it["volume"] = t(j.find("JournalIssue/Volume"))
    it["issue"] = t(j.find("JournalIssue/Issue"))
    pdate = j.find("JournalIssue/PubDate")
    if pdate is not None:
        it["issued"] = parse_date(" ".join(x for x in (t(pdate.find("Year")) or t(pdate.find("MedlineDate")),
                                                       t(pdate.find("Month")), t(pdate.find("Day"))) if x))
    it["page"] = t(art.find("Pagination/MedlinePgn"))
    it["abstract"] = " ".join(t(a) for a in art.findall("Abstract/AbstractText"))
    for aid in root.findall(".//PubmedData/ArticleIdList/ArticleId"):
        if aid.get("IdType") == "doi":
            it["DOI"] = t(aid)
        if aid.get("IdType") == "pmc":
            it["PMCID"] = t(aid)
    if it.get("DOI"):
        try:  # Crossref data is usually more complete (full journal name, page ranges)
            d = by_doi(it["DOI"])
            d["PMID"] = pid
            if it.get("PMCID"):
                d["PMCID"] = it["PMCID"]
            if not d.get("abstract") and it.get("abstract"):
                d["abstract"] = it["abstract"]
            return d
        except Exception:
            pass
    return {k: v for k, v in it.items() if v}


def by_arxiv(q: str) -> Dict[str, Any]:
    m = re.search(r"(\d{4}\.\d{4,5})(v\d+)?", q)
    aid = m.group(1) if m else q.strip()
    raw = _get(f"https://export.arxiv.org/api/query?id_list={aid}", "application/atom+xml")
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(raw)
    e = root.find("a:entry", ns)
    if e is None or e.find("a:title", ns) is None:
        raise LookupError(f"arXiv paper {aid} was not found.")
    t = lambda p: re.sub(r"\s+", " ", (e.findtext(p, "", ns) or "")).strip()  # noqa: E731
    it = {"type": "manuscript", "title": t("a:title"), "author": [parse_name_fl(a.findtext("a:name", "", ns))
                                                                  for a in e.findall("a:author", ns)],
          "issued": parse_date(t("a:published")[:10]), "abstract": t("a:summary"), "publisher": "arXiv",
          "number": f"arXiv:{aid}", "URL": f"https://arxiv.org/abs/{aid}", "genre": "Preprint"}
    doi = t("x:doi")
    if doi:
        try:
            return by_doi(doi)
        except Exception:
            it["DOI"] = doi
    else:
        it["DOI"] = f"10.48550/arXiv.{aid}"
    return it


def search_title(q: str, rows: int = 8) -> List[Dict[str, Any]]:
    """Crossref bibliographic search: returns candidates for the user to choose from."""
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode({"query.bibliographic": q, "rows": rows})
    j = json.loads(_get(url))
    out = []
    for w in j.get("message", {}).get("items", []):
        if w.get("type") in ("component", "journal-issue", "journal", "journal-volume", "grant"):
            continue
        title = tidy((w.get("title") or [""])[0])
        sub = tidy((w.get("subtitle") or [""])[0])
        if sub and title and sub.lower() not in title.lower():
            title = title.rstrip(":") + ": " + sub
        d: Dict[str, Any] = {"type": CROSSREF_TYPES.get(w.get("type"), "article-journal"),
                             "title": title, "DOI": norm_doi(w.get("DOI", "")),
                             "container-title": tidy((w.get("container-title") or [""])[0]),
                             "volume": w.get("volume", ""), "issue": w.get("issue", ""),
                             "page": w.get("page", "") or str(w.get("article-number", "") or ""),
                             "publisher": tidy(w.get("publisher", ""))}
        au = []
        for a in w.get("author", []):
            if a.get("family"):
                au.append({"family": tidy(a["family"]), "given": tidy(a.get("given", ""))})
            elif a.get("name"):
                au.append({"literal": tidy(a["name"])})
        d["author"] = au
        if w.get("editor") and not au:
            d["editor"] = [{"family": tidy(a.get("family", "")), "given": tidy(a.get("given", ""))} if a.get("family")
                           else {"literal": tidy(a.get("name", ""))} for a in w["editor"] if a.get("family") or a.get("name")]
        for k in ("published-print", "published-online", "issued", "created"):
            if w.get(k, {}).get("date-parts") and w[k]["date-parts"][0][0]:
                d["issued"] = {"date-parts": [w[k]["date-parts"][0]]}
                break
        d["_score"] = w.get("score", 0)
        out.append({k: v for k, v in d.items() if v not in ("", [], None)})
    return out


def lookup(q: str) -> Dict[str, Any]:
    """Returns {'items': [...], 'kind': ..., 'choose': bool}. A title search returns several candidates."""
    q = q.strip()
    if not q:
        raise LookupError("Type a DOI, ISBN, PubMed ID, arXiv ID or a title.")
    kind = classify(q)
    try:
        if kind == "doi":
            return {"kind": kind, "items": [by_doi(q)], "choose": False}
        if kind == "isbn":
            return {"kind": kind, "items": [by_isbn(q)], "choose": False}
        if kind == "pmid":
            return {"kind": kind, "items": [by_pmid(q)], "choose": False}
        if kind == "arxiv":
            return {"kind": kind, "items": [by_arxiv(q)], "choose": False}
        items = search_title(q)
        if not items:
            raise LookupError("Nothing was found. Try the DOI, or add the reference manually.")
        return {"kind": "title", "items": items, "choose": True}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503, 504):
            raise LookupError(f"The lookup service answered with an error ({e.code}).")
        raise LookupError("PolyCite could not reach the internet to look this up. Check your connection, or add the "
                          "reference manually.")


def all_dois(text: str, limit: int = 6) -> List[str]:
    """The DOIs printed in a text, in the order they appear, without repeats."""
    out: List[str] = []
    for m in re.finditer(r"\b(10\.\d{4,9}/[^\s\"<>{}|\\^`]+)", text or ""):
        d = norm_doi(re.sub(r"[).,;\]]+$", "", m.group(1)))
        if d and d.lower() not in [x.lower() for x in out]:
            out.append(d)
            if len(out) >= limit:
                break
    return out


def first_doi(text: str) -> Optional[str]:
    d = all_dois(text, 1)
    return d[0] if d else None
