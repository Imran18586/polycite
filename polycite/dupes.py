"""Finding duplicate references: same DOI, or nearly the same title with the same year and first author."""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any, Dict, List

from .formats import norm_doi
from .store import fold, year_of


def _first_author(d: Dict[str, Any]) -> str:
    a = (d.get("author") or d.get("editor") or [{}])[0]
    return fold(a.get("family") or a.get("literal") or "")


def find(items: List[Dict[str, Any]]) -> List[List[int]]:
    live = [d for d in items if not d.get("_meta", {}).get("deleted")]
    parent = {d["id"]: d["id"] for d in live}

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def join(a, b):
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    by_doi: Dict[str, int] = {}
    for d in live:
        doi = norm_doi(d.get("DOI", "")).lower()  # 10.1000/ABC and https://doi.org/10.1000/abc are the same DOI
        if doi:
            if doi in by_doi:
                join(by_doi[doi], d["id"])
            else:
                by_doi[doi] = d["id"]
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for d in live:
        t = fold(d.get("title", ""))
        if len(t) < 8:
            continue
        buckets.setdefault(t[:12], []).append(d)
    for group in buckets.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                da, db = norm_doi(a.get("DOI", "")).lower(), norm_doi(b.get("DOI", "")).lower()
                if da and db and da != db:
                    continue
                ya, yb = year_of(a), year_of(b)
                if ya and yb and abs(int(ya) - int(yb)) > 1:
                    continue
                fa, fb = _first_author(a), _first_author(b)
                if fa and fb and fa != fb and not (fa.startswith(fb) or fb.startswith(fa)):
                    continue
                if SequenceMatcher(None, fold(a.get("title", "")), fold(b.get("title", ""))).ratio() >= 0.92:
                    join(a["id"], b["id"])
    groups: Dict[int, List[int]] = {}
    for d in live:
        groups.setdefault(root(d["id"]), []).append(d["id"])
    return [sorted(g) for g in groups.values() if len(g) > 1]


def merged(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Fills empty fields of the most complete record from the others."""
    items = sorted(items, key=lambda d: -sum(1 for k, v in d.items() if v and not k.startswith("_")))
    out = {k: v for k, v in items[0].items() if not k.startswith("_") and k != "id"}
    for d in items[1:]:
        for k, v in d.items():
            if k.startswith("_") or k == "id":
                continue
            if v and not out.get(k):
                out[k] = v
    return out
