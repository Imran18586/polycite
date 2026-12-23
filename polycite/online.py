"""Search Online: find papers in Semantic Scholar, OpenAlex and Crossref and add them to the library.

Both are free scholarly databases with public search services (Semantic Scholar: about 200 million papers;
OpenAlex: about 250 million works). Only the words typed in the search box are sent. Google Scholar has no
public search service and does not allow programs to search it, so it is not included.

Results are converted to CSL-JSON; when a result has a DOI, the full record is fetched from doi.org when it is
added, so the reference is as complete as one added by DOI.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

from . import lookup
from .formats import looks_like_organisation, norm_doi

S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
S2_FIELDS = "title,year,authors,venue,journal,externalIds,citationCount,openAccessPdf,publicationTypes,publicationDate,url"
OA_URL = "https://api.openalex.org/works"
OA_SELECT = ("id,doi,title,display_name,publication_year,publication_date,type,authorships,primary_location,"
             "biblio,cited_by_count,open_access,best_oa_location")

PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di", "da", "dos", "du", "la", "le", "ten", "ter", "al", "el", "bin", "ibn"}


class SearchError(Exception):
    pass


def split_name(full: str) -> Dict[str, str]:
    """'Jörg Henseler' -> family Henseler, given Jörg; 'Ludwig van Beethoven' -> family 'van Beethoven'."""
    s = re.sub(r"\s+", " ", (full or "").strip())
    if not s:
        return {}
    if "," in s:  # already 'Family, Given'
        f, g = s.split(",", 1)
        return {"family": f.strip(), "given": g.strip()}
    parts = s.split(" ")
    if len(parts) == 1:
        return {"literal": s} if re.fullmatch(r"[A-Z0-9&\-]{2,}", s) else {"family": parts[0]}  # OECD, UNESCO
    if looks_like_organisation(s):
        return {"literal": s}  # 'World Health Organization' is one name, not given 'World Health', family 'Organization'
    i = len(parts) - 1
    while i > 1 and parts[i - 1].lower() in PARTICLES:
        i -= 1
    if parts[-1].rstrip(".").lower() in ("jr", "sr", "ii", "iii", "iv") and len(parts) > 2:  # 'John Smith Jr.'
        return {"family": parts[-2], "given": " ".join(parts[:-2]), "suffix": parts[-1]}
    return {"family": " ".join(parts[i:]), "given": " ".join(parts[:i])}


def _year_item(year, date: str = "") -> Optional[Dict[str, Any]]:
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", date or "")
    if m:
        return {"date-parts": [[int(m.group(1)), int(m.group(2)), int(m.group(3))]]}
    if year:
        try:
            return {"date-parts": [[int(year)]]}
        except (TypeError, ValueError):
            return None
    return None


def _pages(first, last) -> str:
    first, last = str(first or "").strip(), str(last or "").strip()
    if first and last and last != first:
        return f"{first}-{last}"
    return first


def _clean(d: Dict[str, Any]) -> Dict[str, Any]:
    """Drop empty fields; turn HTML codes (&amp; and tags such as <i>) in texts into plain characters."""
    out = {}
    for k, v in d.items():
        if isinstance(v, str):
            v = html.unescape(re.sub(r"<[^>]+>", "", v)).strip()
        if v not in ("", None, [], {}):
            out[k] = v
    return out


# ------------------------------------------------------------------ Semantic Scholar
S2_TYPES = {"JournalArticle": "article-journal", "Review": "article-journal", "Conference": "paper-conference",
            "Book": "book", "BookSection": "chapter", "Dataset": "dataset", "Thesis": "thesis", "Editorial": "article-journal",
            "LettersAndComments": "article-journal", "CaseReport": "article-journal", "ClinicalTrial": "article-journal"}


def parse_s2(j: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for p in j.get("data") or []:
        title = (p.get("title") or "").strip()
        if not title:
            continue
        ext = p.get("externalIds") or {}
        jr = p.get("journal") or {}
        types = p.get("publicationTypes") or []
        typ = next((S2_TYPES[t] for t in types if t in S2_TYPES), "article-journal" if (jr.get("name") or p.get("venue")) else "article")
        venue = (jr.get("name") or p.get("venue") or "").strip()
        csl = _clean({
            "type": typ, "title": title,
            "author": [a for a in (split_name(x.get("name", "")) for x in (p.get("authors") or [])) if a],
            "issued": _year_item(p.get("year"), p.get("publicationDate") or ""),
            "container-title": venue, "volume": str(jr.get("volume") or "").strip(),
            "page": re.sub(r"\s+", "", str(jr.get("pages") or "")).replace("–", "-"),
            "DOI": norm_doi(ext["DOI"]).lower() if ext.get("DOI") else "",
            "PMID": str(ext.get("PubMed") or ""),
        })
        if not csl.get("DOI") and ext.get("ArXiv"):
            csl["URL"] = "https://arxiv.org/abs/" + ext["ArXiv"]
            if not jr.get("volume") and (not venue or "arxiv" in venue.lower()):
                csl["type"] = "article"; csl["container-title"] = "arXiv"; csl["number"] = "arXiv:" + ext["ArXiv"]
        pdf = (p.get("openAccessPdf") or {}).get("url") or ""
        out.append({"source": "Semantic Scholar", "csl": csl, "cites": p.get("citationCount"), "pdf": pdf,
                    "link": p.get("url") or ""})
    return out


def search_s2(q: str, limit: int = 20, year: str = "", key: str = "") -> List[Dict[str, Any]]:
    params = {"query": q, "limit": max(1, min(limit, 100)), "fields": S2_FIELDS}
    if year:
        params["year"] = year
    headers = {"Accept": "application/json", "User-Agent": lookup.UA}
    if key:
        headers["x-api-key"] = key
    req = urllib.request.Request(S2_URL + "?" + urllib.parse.urlencode(params), headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=lookup.TIMEOUT, context=lookup._ctx()) as r:
                return parse_s2(json.loads(r.read()))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:  # keyless searches share one pool for all users worldwide
                time.sleep(1.2 * (attempt + 1))
                continue
            if e.code == 429:
                raise SearchError("Semantic Scholar is busy right now (its free service is shared by everyone).")
            raise SearchError(f"Semantic Scholar answered with an error ({e.code}).")
    return []


# ------------------------------------------------------------------ OpenAlex
OA_TYPES = {"article": "article-journal", "review": "article-journal", "letter": "article-journal", "editorial": "article-journal",
            "book": "book", "book-chapter": "chapter", "dissertation": "thesis", "preprint": "article", "report": "report",
            "dataset": "dataset", "proceedings-article": "paper-conference", "reference-entry": "entry-encyclopedia",
            "standard": "standard", "peer-review": "review", "other": "document"}


def parse_openalex(j: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for w in j.get("results") or []:
        title = (w.get("title") or w.get("display_name") or "").strip()
        if not title:
            continue
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        typ = OA_TYPES.get(w.get("type") or "", "article-journal")
        if typ == "article-journal" and (src.get("type") == "conference"):
            typ = "paper-conference"
        if typ == "article-journal" and src.get("type") == "repository":
            typ = "article"
        b = w.get("biblio") or {}
        authors = []
        for a in w.get("authorships") or []:
            n = (a.get("author") or {}).get("display_name") or a.get("raw_author_name") or ""
            nm = split_name(n)
            if nm:
                authors.append(nm)
        doi = w.get("doi") or ""
        csl = _clean({
            "type": typ, "title": title, "author": authors,
            "issued": _year_item(w.get("publication_year"), w.get("publication_date") or ""),
            "container-title": (src.get("display_name") or "").strip() if src.get("type") != "repository" else "",
            "publisher": (src.get("host_organization_name") or "").strip() if typ in ("book", "chapter", "report") else "",
            "volume": str(b.get("volume") or ""), "issue": str(b.get("issue") or ""),
            "page": _pages(b.get("first_page"), b.get("last_page")),
            "DOI": norm_doi(doi) if doi else "",
        })
        pdf = ((w.get("best_oa_location") or {}).get("pdf_url") or (w.get("open_access") or {}).get("oa_url") or "")
        out.append({"source": "OpenAlex", "csl": csl, "cites": w.get("cited_by_count"), "pdf": pdf,
                    "link": w.get("id") or ""})
    return out


def search_openalex(q: str, limit: int = 20, year: str = "", key: str = "") -> List[Dict[str, Any]]:
    # a search filter is billed like a list request (a tenth of ?search=), so the free daily budget lasts ten times longer
    f = ["title_and_abstract.search:" + re.sub(r"[,|]", " ", q)]
    if year:
        a, _, b = year.partition("-")
        if a:
            f.append(f"from_publication_date:{a}-01-01")
        if b:
            f.append(f"to_publication_date:{b}-12-31")
    params = {"filter": ",".join(f), "per_page": max(1, min(limit, 100)), "select": OA_SELECT}
    headers = {"Accept": "application/json", "User-Agent": lookup.UA}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(OA_URL + "?" + urllib.parse.urlencode(params), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=lookup.TIMEOUT, context=lookup._ctx()) as r:
            return parse_openalex(json.loads(r.read()))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise SearchError("OpenAlex: today's free searches for your internet connection are used up (without a key "
                              "they are shared by everyone on your network). A free OpenAlex key gives you your own.")
        if e.code in (401, 403):
            raise SearchError("OpenAlex did not accept the API key. Open the confirmation e-mail from OpenAlex, or check "
                              "the key in Search Online \u2192 API keys.")
        raise SearchError(f"OpenAlex answered with an error ({e.code}).")


# ------------------------------------------------------------------ Crossref (free, no key, 160+ million DOIs)
CR_URL = "https://api.crossref.org/works"
CR_SELECT = "DOI,title,author,container-title,volume,issue,page,issued,published-print,published-online,type,is-referenced-by-count,publisher"
CR_TYPES = {"journal-article": "article-journal", "book-chapter": "chapter", "proceedings-article": "paper-conference",
            "book": "book", "monograph": "book", "edited-book": "book", "reference-book": "book", "posted-content": "article",
            "dissertation": "thesis", "report": "report", "dataset": "dataset", "reference-entry": "entry-encyclopedia"}


def parse_crossref(j: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for w in (j.get("message") or {}).get("items") or []:
        title = re.sub(r"<[^>]+>", "", ((w.get("title") or [""])[0] or "")).strip()
        if not title or w.get("type") in ("component", "peer-review", "journal-issue", "journal"):
            continue
        au = []
        for a in w.get("author") or []:
            if a.get("family"):
                au.append(_clean({"family": a["family"], "given": a.get("given", "")}))
            elif a.get("name"):
                au.append({"literal": a["name"]})
        issued = None
        for k in ("published-print", "published-online", "issued"):
            dp = (w.get(k) or {}).get("date-parts")
            if dp and dp[0] and dp[0][0]:
                issued = {"date-parts": [dp[0]]}
                break
        typ = CR_TYPES.get(w.get("type") or "", "article-journal")
        csl = _clean({"type": typ, "title": title, "author": au, "issued": issued,
                      "container-title": ((w.get("container-title") or [""])[0] or "").strip(),
                      "volume": str(w.get("volume") or ""), "issue": str(w.get("issue") or ""), "page": str(w.get("page") or ""),
                      "publisher": (w.get("publisher") or "") if typ in ("book", "chapter", "report", "thesis") else "",
                      "DOI": norm_doi(w.get("DOI") or "").lower()})
        pdf = ""  # Crossref links are publisher links, often behind a paywall: not shown as free PDFs
        out.append({"source": "Crossref", "csl": csl, "cites": w.get("is-referenced-by-count"), "pdf": pdf,
                    "link": "https://doi.org/" + csl["DOI"] if csl.get("DOI") else ""})
    return out


def search_crossref(q: str, limit: int = 20, year: str = "", key: str = "") -> List[Dict[str, Any]]:
    params = {"query.bibliographic": q, "rows": max(1, min(limit, 50)), "select": CR_SELECT}
    if year:
        a, _, b = year.partition("-")
        f = []
        if a:
            f.append(f"from-pub-date:{a}")
        if b:
            f.append(f"until-pub-date:{b}")
        if f:
            params["filter"] = ",".join(f)
    try:
        return parse_crossref(json.loads(lookup._get(CR_URL + "?" + urllib.parse.urlencode(params))))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise SearchError("Crossref is busy right now.")
        raise SearchError(f"Crossref answered with an error ({e.code}).")


# ------------------------------------------------------------------ all sources
def _tkey(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())[:80]


def _year(c: Dict[str, Any]) -> Optional[int]:
    try:
        return int(c["issued"]["date-parts"][0][0])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def _same_paper(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """Two search results are the same paper when their DOIs are equal. Without a DOI on one side, the titles must
    be equal and the years at most one apart. Two different DOIs are always two different publications
    (for example a conference paper and the later journal article with the same title)."""
    da, db = norm_doi(a.get("DOI", "")).lower(), norm_doi(b.get("DOI", "")).lower()
    if da and db:
        return da == db
    ta, tb = _tkey(a.get("title", "")), _tkey(b.get("title", ""))
    if not ta or ta != tb:
        return False
    ya, yb = _year(a), _year(b)
    return ya is None or yb is None or abs(ya - yb) <= 1


def merge(lists: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Interleave the sources (best matches of each first) and merge the same paper found in both."""
    out: List[Dict[str, Any]] = []
    seen: Dict[str, Dict[str, Any]] = {}
    longest = max((len(x) for x in lists), default=0)
    for i in range(longest):
        for lst in lists:
            if i >= len(lst):
                continue
            r = lst[i]
            c = r["csl"]
            keys = [k for k in ("doi:" + c.get("DOI", "").lower() if c.get("DOI") else "", "t:" + _tkey(c.get("title", ""))) if k and k != "t:"]
            hit = next((seen[k] for k in keys if k in seen and _same_paper(seen[k]["csl"], c)), None)
            if hit:  # same paper: complete the first record with the other's details
                for k, v in c.items():
                    hit["csl"].setdefault(k, v)
                if r["source"] not in hit["source"]:
                    hit["source"] += " + " + r["source"]
                hit["cites"] = max(x for x in (hit.get("cites"), r.get("cites"), 0) if x is not None)
                hit["pdf"] = hit.get("pdf") or r.get("pdf")
                for k in keys:
                    seen.setdefault(k, hit)
                continue
            item = dict(r, csl=dict(c))
            for k in ("pdf", "link"):  # only web addresses are passed on to the window
                if not re.match(r"https?://", str(item.get(k) or ""), re.I):
                    item[k] = ""
            out.append(item)
            for k in keys:
                seen.setdefault(k, item)
    return out


ID_NAMES = {"doi": "DOI", "isbn": "ISBN", "pmid": "PubMed", "arxiv": "arXiv"}


def identifiers(q: str) -> List[str]:
    """DOIs, ISBNs, PubMed or arXiv IDs typed or pasted (one or several); [] for an ordinary search."""
    q = (q or "").strip()
    if not q:
        return []
    lines = [x.strip() for x in re.split(r"[\r\n]+", q) if x.strip()]
    toks = lines if len(lines) > 1 else [t for t in re.split(r"[\s,;]+", q) if t]
    if len(toks) == 1 or len(lines) > 1:
        if all(lookup.classify(t) != "title" for t in toks):
            return toks[:50]
    if lookup.classify(q) in ("isbn", "pmid", "arxiv") and len(lines) == 1:  # e.g. an ISBN written with spaces
        return [q]
    if all(lookup.classify(t) != "title" for t in toks):
        return toks[:50]
    return []


def by_identifiers(ids: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    res, msgs = [], []
    with ThreadPoolExecutor(max_workers=4) as ex:
        out = list(ex.map(lambda t: (t, _one_id(t)), ids))
    for t, r in out:
        if isinstance(r, Exception):
            msgs.append(f"{t}: {r}")
        else:
            res.append(r)
    return res, msgs


def _one_id(t: str):
    try:
        j = lookup.lookup(t)
        it = j["items"][0]
        return {"source": ID_NAMES.get(j["kind"], j["kind"]), "csl": _clean(dict(it)), "cites": None, "pdf": "", "link": "", "exact": True}
    except Exception as e:  # noqa: BLE001
        return e


def search(q: str, where: str = "both", limit: int = 20, year: str = "", keys: Optional[Dict[str, str]] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Returns (results, messages). One source failing does not stop the others. DOIs, ISBNs, PubMed and
    arXiv IDs are fetched directly (exact records) instead of searched."""
    q = (q or "").strip()
    ids = identifiers(q)
    if ids:
        res, msgs = by_identifiers(ids)
        if not res:
            raise SearchError(" ".join(msgs) or "Nothing was found for this identifier.")
        return res, msgs
    if len(q) < 2:
        raise SearchError("Type at least two letters: words from the title, an author, or a topic.")
    keys = keys or {}
    jobs = []
    if where in ("both", "all", "s2"):
        jobs.append(("Semantic Scholar", lambda: search_s2(q, limit, year, keys.get("s2", ""))))
    if where in ("both", "all", "openalex"):
        jobs.append(("OpenAlex", lambda: search_openalex(q, limit, year, keys.get("openalex", ""))))
    if where in ("both", "all", "crossref"):
        jobs.append(("Crossref", lambda: search_crossref(q, limit, year)))
    results, msgs = [], []
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [(name, ex.submit(fn)) for name, fn in jobs]
        for name, f in futs:
            try:
                results.append(f.result())
            except SearchError as e:
                msgs.append(str(e))
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                msgs.append(f"{name} could not be reached. Check your internet connection.")
    if not any(results) and msgs:
        raise SearchError(" ".join(msgs))
    return merge(results), msgs


def complete(csl: Dict[str, Any]) -> Dict[str, Any]:
    """The record to save: the full DOI record when there is a DOI (more complete), else the search result."""
    if csl.get("DOI"):
        try:
            full = lookup.by_doi(csl["DOI"])
            for k, v in csl.items():  # keep what the DOI record lacks (e.g. pages from OpenAlex)
                full.setdefault(k, v)
            return full
        except Exception:  # noqa: BLE001  (offline, DOI not registered with doi.org...)
            pass
    return dict(csl)
