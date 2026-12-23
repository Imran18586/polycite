"""Recognising a PDF: find its DOI (or arXiv ID) in the first pages, otherwise use its title, then look it up."""
from __future__ import annotations

import io
import re
from typing import Any, Dict, Optional

from .lookup import all_dois, by_arxiv, by_doi, search_title
from .store import fold


def pdf_text(data: bytes, pages: int = 3) -> Dict[str, str]:
    from pypdf import PdfReader
    try:
        r = PdfReader(io.BytesIO(data), strict=False)
    except Exception:
        return {"text": "", "title": ""}
    text = []
    for p in r.pages[:pages]:
        try:
            text.append(p.extract_text() or "")
        except Exception:
            continue
    title = ""
    try:
        title = (r.metadata.title or "") if r.metadata else ""
    except Exception:
        pass
    return {"text": "\n".join(text), "title": title}


def _guess_title(text: str) -> str:
    """The first long line that looks like a title (no journal headers, no e-mail addresses)."""
    for line in text.split("\n")[:40]:
        s = line.strip()
        if 25 <= len(s) <= 250 and not re.search(r"(@|doi|journal|volume|issn|http|copyright|received|abstract|©|vol\.)",
                                                 s, re.I) and len(s.split()) >= 4:
            return s
    return ""


def _title_in_text(title: str, text: str, meta_title: str = "") -> bool:
    """True when most of the title's words are printed in the PDF's first pages (or it is the PDF's own title).
    A PDF without readable text (a scan) cannot contradict the DOI, so the DOI is trusted."""
    words = [w for w in fold(title).split() if len(w) > 3]
    body = fold(text)
    if len(body) < 200 or not words:
        return True
    have = set(body.split()) | set(fold(meta_title).split())
    joined = body.replace(" ", "")  # words broken by line ends or ligatures
    found = sum(1 for w in words if w in have or w in joined)
    return found / len(words) >= 0.7


def _author_in_text(item: Dict[str, Any], text: str) -> bool:
    """True when the first author's family name is printed in the PDF (or cannot be checked)."""
    names = item.get("author") or item.get("editor") or []
    fam = fold((names[0].get("family") or names[0].get("literal") or "") if names else "")
    body = fold(text)
    if not fam or len(body) < 200:
        return True
    return fam.split(" ")[-1] in body.replace(" ", "") or fam in body


def recognise(data: bytes) -> Dict[str, Any]:
    """Returns {'item': CSL item or None, 'how': text}."""
    info = pdf_text(data)
    text = info["text"]
    # A PDF's first pages often print other papers' DOIs too (in the reference list, or "comment on ..."). A DOI is
    # accepted only when the title it leads to is really printed in this PDF; otherwise the next DOI is tried.
    unconfirmed = None
    for doi in all_dois(text):
        try:
            item = by_doi(doi)
        except Exception:
            continue
        if _title_in_text(item.get("title", ""), text, info["title"]):
            return {"item": item, "how": f"DOI {doi} found in the PDF"}
        if unconfirmed is None:
            unconfirmed = (doi, item)
    m = re.search(r"arXiv:\s?(\d{4}\.\d{4,5})", text)
    if m:
        try:
            return {"item": by_arxiv(m.group(1)), "how": f"arXiv {m.group(1)} found in the PDF"}
        except Exception:
            pass
    for cand in (info["title"], _guess_title(text)):
        cand = (cand or "").strip()
        if len(cand) < 15 or re.search(r"\.(docx?|pdf)$|untitled|microsoft word", cand, re.I):
            continue
        try:
            hits = search_title(cand, rows=3)
        except Exception:
            break
        for h in hits:
            a, b = set(fold(h.get("title", "")).split()), set(fold(cand).split())
            if a and b and len(a & b) / max(len(a), len(b)) >= 0.8 and _author_in_text(h, text):
                h.pop("_score", None)
                return {"item": h, "how": "matched by title"}
    if unconfirmed:  # the only clue: say clearly that it could not be confirmed
        return {"item": unconfirmed[1], "how": f"DOI {unconfirmed[0]} found in the PDF, but its title is not printed "
                                               "on the first pages: please check that this is the right reference"}
    t = _guess_title(text) or info["title"]
    return {"item": {"type": "article-journal", "title": t} if t else None, "how": "not recognised"}
