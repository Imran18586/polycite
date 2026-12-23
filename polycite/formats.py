"""Reading and writing reference files: RIS, BibTeX/BibLaTeX, EndNote XML, EndNote tagged (.enw), PubMed/MEDLINE
(.nbib) and CSL-JSON. Everything is converted to CSL-JSON items."""
from __future__ import annotations

import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Tuple

NAME_FIELDS = ("author", "editor", "translator", "collection-editor", "container-author")


# ====================================================================== shared helpers

_ORG_STRONG = re.compile(r"\b(organi[sz]ation|association|institute|institution|university|college|ministry|department|"
                         r"agency|committee|society|foundation|commission|consortium|collaboration|collaborators|"
                         r"federation|academy|authority|network|initiative|programme|program|project|team|"
                         r"corporation|company|inc|ltd|llc|gmbh|press|hospital|school|union|nations|government|"
                         r"parliament|congress|bureau|secretariat|service|services|trust|fund|library|museum|"
                         r"laboratory|laboratories|alliance|partnership|forum|federal|national|international)\b", re.I)
_ORG_WEAK = re.compile(r"\b(council|bank|group|office|centre|center|board|club|panel|court|unit|division|staff)\b", re.I)
_ORG_FIRST = {"world", "central", "national", "european", "federal", "reserve", "royal", "working", "research", "editorial",
              "advisory", "study", "task", "expert", "city", "county", "state", "privy", "british", "arts", "home",
              "foreign", "patent", "cabinet", "development", "investment", "security", "data", "writing", "steering",
              "review", "health", "medical", "science", "african", "asian", "islamic", "american", "the", "district"}
_CONNECT = re.compile(r"\b(of|for|and|the|on|in|to|at)\b|&", re.I)
_PARTICLES = {"van", "von", "de", "der", "den", "da", "di", "du", "la", "le", "del", "dos", "das", "bin", "al", "el",
              "ibn", "ter", "ten", "zu", "zur", "af", "av", "st.", "st"}


def looks_like_organisation(s: str) -> bool:
    """True for names such as 'World Health Organization' or 'OECD', False for people such as 'Tyler Bank'."""
    words = s.split(" ")
    if len(words) == 1:
        return True  # a single word: an organisation, an acronym or a mononym, kept exactly as written
    if re.search(r"\b[A-Z]\.", s):
        return False  # initials: a person ("John A. Bank")
    if _ORG_STRONG.search(s):
        return True
    if _ORG_WEAK.search(s):
        if _CONNECT.search(s) or words[0].lower() in _ORG_FIRST:
            return True
        return len(words) >= 3 and _ORG_WEAK.search(words[-1]) is not None and not any(
            w.lower() in _PARTICLES for w in words)
    return bool(len(words) > 3 and re.search(r"\b(of|for|and|the)\b|&", s))


def parse_name(s: str) -> Dict[str, str]:
    """'Smith, John A.' / 'John A. Smith' / 'World Health Organization' -> CSL name."""
    s = re.sub(r"\s+", " ", str(s or "")).strip().strip(",;")
    if not s:
        return {}
    if s.startswith("{") and s.endswith("}"):
        return {"literal": s[1:-1]}
    if "," in s:
        parts = [p.strip() for p in s.split(",")]
        fam, given = parts[0], parts[1] if len(parts) > 1 else ""
        n = {"family": fam, "given": given}
        if len(parts) > 2 and parts[2]:
            n = {"family": fam, "given": parts[2], "suffix": parts[1]} if re.fullmatch(r"(Jr|Sr|I{1,3}|IV)\.?", parts[1]) \
                else {"family": fam, "given": given, "suffix": parts[2]}
        return {k: v for k, v in n.items() if v}
    if looks_like_organisation(s):
        return {"literal": s}
    words = s.split(" ")
    suffix = ""
    if len(words) > 2 and re.fullmatch(r"(Jr|Sr|II|III|IV)\.?", words[-1]):
        suffix = words.pop()
    i = len(words) - 1
    while i > 1 and words[i - 1].lower() in _PARTICLES:
        i -= 1
    n = {"family": " ".join(words[i:]), "given": " ".join(words[:i])}
    if suffix:
        n["suffix"] = suffix
    return n


def name_str(n: Dict[str, str], style: str = "last, first") -> str:
    if n.get("literal"):
        return n["literal"]
    fam = " ".join(x for x in (n.get("non-dropping-particle"), n.get("family")) if x)
    giv = " ".join(x for x in (n.get("given"), n.get("dropping-particle")) if x)
    if style == "last, first":
        return f"{fam}, {giv}".strip(", ") + (f", {n['suffix']}" if n.get("suffix") else "")
    return f"{giv} {fam}".strip()



_MONTHS = {m_: i for i, m_ in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                         "dec"], 1)}


def _valid_parts(y: int, mo=None, d=None) -> List[int]:
    """Year, month and day with impossible months or days left out (2020-13-45 -> 2020)."""
    parts = [int(y)]
    if mo is not None and 1 <= int(mo) <= 12:
        parts.append(int(mo))
        if d is not None and 1 <= int(d) <= 31:
            import calendar
            if int(d) <= calendar.monthrange(int(y) if int(y) > 0 else 2000, int(mo))[1]:
                parts.append(int(d))
    return parts


def parse_date(s: str) -> Dict[str, Any]:
    s = str(s or "").strip()
    if not s:
        return {}
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
    if m and 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(3)) <= 31:  # 20200305
        return {"date-parts": [_valid_parts(m.group(1), m.group(2), m.group(3))]}
    m = re.match(r"^(\d{4})(?![\d])(?:[-/](\d{1,2})(?![\d])(?:[-/](\d{1,2})(?![\d]))?)?", s)
    if m and not m.group(2) and re.search(r"[A-Za-z]", s[4:]):
        m = None  # "2020 Mar 5": handled below with the month name
    if m:
        return {"date-parts": [_valid_parts(m.group(1), m.group(2), m.group(3))]}
    m = re.search(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?!\d)", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if a > 12 >= b:  # 25/03/2020: day first
            return {"date-parts": [_valid_parts(y, b, a)]}
        if b > 12 >= a:  # 03/25/2020: month first
            return {"date-parts": [_valid_parts(y, a, b)]}
        if a == b:
            return {"date-parts": [_valid_parts(y, a, b)]}
        # 03/05/2020 is 3 May in most of the world and 5 March in the United States: the year is certain, so
        # only the year is kept rather than guessing a month that may be wrong
        return {"date-parts": [[y]]}
    y = re.search(r"(?<!\d)(1[5-9]\d\d|20\d\d)(?!\d)", s)
    mo = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", s, re.I)
    if y:
        parts = [int(y.group(1))]
        if mo:
            month = _MONTHS[mo.group(1).lower()[:3]]
            dm = re.search(r"\b(\d{1,2})\b", s[:y.start()] + " " + s[y.end():])
            parts = _valid_parts(parts[0], month, int(dm.group(1)) if dm else None)
        return {"date-parts": [parts]}
    return {"literal": s}



def date_str(d: Dict[str, Any], sep: str = "/") -> str:
    """2020/03/05 (month and day always with two digits, as RIS and ISO dates require)."""
    try:
        parts = d["date-parts"][0]
        return sep.join(str(x) if i == 0 else f"{int(x):02d}" for i, x in enumerate(parts))
    except (KeyError, IndexError, TypeError, ValueError):
        return (d or {}).get("literal", "") if isinstance(d, dict) else ""


def year(d: Dict[str, Any]) -> str:
    try:
        return str(d["issued"]["date-parts"][0][0])
    except (KeyError, IndexError, TypeError):
        return ""


def pages(s: str) -> str:
    return re.sub(r"\s*[-\u2010-\u2015]+\s*", "-", str(s or "").strip())


def norm_doi(s: str) -> str:
    s = str(s or "").strip()
    s = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", s, flags=re.I)
    return s.strip().rstrip(".")


def detect(text: str, filename: str = "") -> str:
    t = text.lstrip("\ufeff \r\n\t")
    fn = filename.lower()
    if fn.endswith((".json",)) or t.startswith(("[", "{")):
        return "csljson"
    if fn.endswith(".xml") or t.startswith("<?xml") or t.startswith("<xml"):
        return "endnotexml"
    if fn.endswith((".bib", ".bibtex")) or re.search(r"^\s*@\w+\s*[{(]", t, re.M):
        return "bibtex"
    if fn.endswith(".nbib") or re.search(r"^PMID-\s", t, re.M):
        return "pubmed"
    if fn.endswith((".enw", ".txt")) and re.search(r"^%[0A-Z] ", t, re.M):
        return "enw"
    if re.search(r"^TY  - ", t, re.M):
        return "ris"
    if re.search(r"^RT [A-Za-z]", t, re.M) and re.search(r"^(A1|T1|YR|JF) ", t, re.M):
        return "refworks"
    if re.search(r"^%[0A-Z] ", t, re.M):
        return "enw"
    raise ValueError("This file format was not recognised. Use RIS (RefMan), BibTeX, EndNote XML, EndNote tagged (.enw), "
                     "RefWorks, PubMed (.nbib) or CSL-JSON.")


def parse_any(text: str, filename: str = "") -> Tuple[List[Dict[str, Any]], str]:
    kind = detect(text, filename)
    fn = {"ris": parse_ris, "bibtex": parse_bibtex, "endnotexml": parse_endnote_xml, "csljson": parse_csljson,
          "pubmed": parse_pubmed, "enw": parse_enw, "refworks": parse_refworks}[kind]
    items = [it for it in fn(text) if it.get("title") or it.get("author")]
    return items, kind


def _tags_of(item):
    return item.pop("_tags", [])


# ====================================================================== RIS
RIS2CSL = {"JOUR": "article-journal", "JFULL": "article-journal", "EJOUR": "article-journal", "ABST": "article-journal",
           "INPR": "article-journal", "BOOK": "book", "EBOOK": "book", "EDBOOK": "book", "CHAP": "chapter",
           "ECHAP": "chapter", "CONF": "paper-conference", "CPAPER": "paper-conference", "THES": "thesis",
           "RPRT": "report", "GOVDOC": "report", "ELEC": "webpage", "WEB": "webpage", "BLOG": "post-weblog",
           "NEWS": "article-newspaper", "MGZN": "article-magazine", "DATA": "dataset", "DBASE": "dataset",
           "UNPB": "manuscript", "MANSCPT": "manuscript", "STAT": "legislation", "BILL": "bill", "CASE": "legal_case",
           "PAT": "patent", "VIDEO": "motion_picture", "MPCT": "motion_picture", "COMP": "software",
           "STAND": "standard", "ENCYC": "entry-encyclopedia", "DICT": "entry-dictionary", "SOUND": "song",
           "MUSIC": "musical_score", "MAP": "map", "ART": "graphic", "PCOMM": "personal_communication",
           "HEAR": "hearing", "GEN": "document", "SER": "book", "CTLG": "book"}
CSL2RIS: Dict[str, str] = {}
for _k, _v in RIS2CSL.items():  # the first RIS type listed for a kind of reference is the one written on export
    CSL2RIS.setdefault(_v, _k)
CSL2RIS.update({"article-journal": "JOUR", "book": "BOOK", "chapter": "CHAP", "paper-conference": "CONF",
                "webpage": "ELEC", "document": "GEN", "motion_picture": "VIDEO", "manuscript": "UNPB",
                "post": "BLOG", "review": "JOUR", "speech": "CONF", "interview": "PCOMM", "report": "RPRT",
                "dataset": "DATA", "thesis": "THES", "software": "COMP", "legislation": "STAT",
                "article-newspaper": "NEWS", "article-magazine": "MGZN", "post-weblog": "BLOG",
                "entry-encyclopedia": "ENCYC", "entry-dictionary": "DICT", "patent": "PAT", "standard": "STAND"})


def parse_ris(text: str) -> List[Dict[str, Any]]:
    out, cur = [], None
    last = None
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        m = re.match(r"^([A-Z][A-Z0-9])  -\s?(.*)$", raw.rstrip())
        if not m:
            if cur is not None and last and raw.strip():
                cur[last][-1] += " " + raw.strip()
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur = {"TY": [val]}
            last = None
            continue
        if cur is None:
            continue
        if tag == "ER":
            out.append(_ris_item(cur))
            cur = None
            continue
        cur.setdefault(tag, []).append(val)
        last = tag
    if cur:
        out.append(_ris_item(cur))
    return out


def _ris_item(r: Dict[str, List[str]]) -> Dict[str, Any]:
    g = lambda *ks: next((r[k][0] for k in ks if r.get(k) and r[k][0]), "")  # noqa: E731
    ris_type = g("TY").upper()
    ty = RIS2CSL.get(ris_type, "article-journal")
    it: Dict[str, Any] = {"type": ty}
    it["title"] = g("TI", "T1", "CT")
    title_from_bt = False
    if not it["title"] and g("BT"):  # whole books often carry their title in BT
        it["title"] = g("BT")
        title_from_bt = True
    authors = r.get("AU", []) + r.get("A1", [])
    eds = r.get("ED", []) + (r.get("A2", []) if ty in ("book", "chapter", "paper-conference", "entry-encyclopedia",
                                                     "entry-dictionary", "report") else [])
    if ris_type == "EDBOOK" and authors and not eds:  # an edited book: the people named are its editors
        eds, authors = authors, []
    if authors:
        it["author"] = [parse_name(a) for a in authors]
    if eds:
        it["editor"] = [parse_name(a) for a in eds]
    if r.get("A3"):
        it["collection-editor"] = [parse_name(a) for a in r["A3"]]
    cont = g("T2", "JF", "JO", "BT", "JA", "J2") if ty != "book" else g("T2") if ty == "book" and False else ""
    if ty == "book":
        cont = ""
        if g("T3", "T2"):
            it["collection-title"] = g("T3", "T2")
    else:
        cont = g("T2", "JF", "JO", "JA", "J2") or ("" if title_from_bt else g("BT"))
        if g("T3"):
            it["collection-title"] = g("T3")
    if cont:
        it["container-title"] = cont
    if g("J2", "JA") and ty == "article-journal":
        it["container-title-short"] = g("J2", "JA")
    d = g("PY", "Y1", "DA")
    if g("DA") and re.match(r"\d{4}", g("DA")) and len(g("DA")) > 4:
        d = g("DA")
    if d:
        it["issued"] = parse_date(d)
    if g("Y2"):
        it["accessed"] = parse_date(g("Y2"))
    for tag, key in (("VL", "volume"), ("IS", "issue"), ("PB", "publisher"), ("CY", "publisher-place"),
                     ("UR", "URL"), ("LA", "language"), ("ET", "edition"), ("N1", "note"), ("M3", "genre"),
                     ("CN", "call-number")):
        v = g(tag)
        if v:
            it[key] = v
    # AN is a database accession number (for example WOS:000123456), not a report or issue number: it is not
    # part of the reference. A report's own number is written in IS (or M1) by reference managers.
    if ty in ("report", "standard", "patent", "bill", "legislation"):
        num = it.pop("issue", "") or g("M1")
        if num:
            it["number"] = num
    if re.fullmatch(r"\d{1,9}", g("AN")) and re.search(r"pubmed|medline|nlm", " ".join(r.get("DB", []) + r.get("DP", [])), re.I):
        it["PMID"] = g("AN")
    ab = g("AB", "N2")
    if ab:
        it["abstract"] = ab
    sp, ep = g("SP"), g("EP")
    if sp:
        it["page"] = pages(sp if not ep or "-" in sp else f"{sp}-{ep}")
    doi = g("DO") or next((norm_doi(x) for x in r.get("UR", []) + r.get("L3", []) if "doi.org/" in x), "")
    m = re.search(r"10\.\d{4,9}/\S+", g("M3", "N1")) if not doi else None
    if m:
        doi = m.group(0)
    if doi:
        it["DOI"] = norm_doi(doi)
    sn = g("SN")
    if sn:
        it["ISBN" if ty in ("book", "chapter") or len(re.sub(r"\D", "", sn)) >= 10 else "ISSN"] = sn
    if ty == "thesis" and not it.get("publisher") and g("PB"):
        it["publisher"] = g("PB")
    it["_tags"] = r.get("KW", [])
    files = [x for x in r.get("L1", []) if x]
    if files:
        it["_files"] = files
    return it


def write_ris(items: List[Dict[str, Any]]) -> str:
    out = []
    for it in items:
        L = [f"TY  - {CSL2RIS.get(it.get('type'), 'GEN')}"]
        add = lambda t, v: L.append(f"{t}  - {v}") if v else None  # noqa: E731
        for n in it.get("author", []):
            add("AU", name_str(n))
        for n in it.get("editor", []):
            add("ED", name_str(n))
        add("TI", it.get("title"))
        if it.get("type") == "book":
            add("T3", it.get("collection-title"))
        else:
            add("T2", it.get("container-title"))
            add("T3", it.get("collection-title"))
        add("J2", it.get("container-title-short"))
        add("PY", year(it))
        da = date_str(it.get("issued", {}))
        if da and len((it.get("issued", {}).get("date-parts") or [[0]])[0]) > 1:
            add("DA", da + "/" * (3 - da.count("/")))  # YYYY/MM/DD/ with empty parts kept, as the RIS format asks
        add("VL", it.get("volume"))
        add("IS", it.get("issue") or (it.get("number") if it.get("type") in ("report", "standard", "patent") else ""))
        add("M3", it.get("genre"))
        p = pages(it.get("page", ""))
        if "-" in p:
            sp, ep = p.split("-", 1)
            add("SP", sp)
            add("EP", ep)
        else:
            add("SP", p)
        add("PB", it.get("publisher"))
        add("CY", it.get("publisher-place"))
        add("ET", it.get("edition"))
        add("SN", it.get("ISBN") or it.get("ISSN"))
        add("DO", it.get("DOI"))
        add("UR", it.get("URL"))
        add("Y2", date_str(it.get("accessed", {})))
        add("LA", it.get("language"))
        add("AB", it.get("abstract"))
        add("N1", it.get("note"))
        for t in (it.get("_meta", {}) or {}).get("tags", []):
            add("KW", t)
        L.append("ER  - ")
        out.append("\n".join(L))
    return "\n\n".join(out) + "\n"


# ====================================================================== BibTeX
LATEX = {r"\"a": "ä", r"\"o": "ö", r"\"u": "ü", r"\"A": "Ä", r"\"O": "Ö", r"\"U": "Ü", r"\"e": "ë", r"\"i": "ï",
         r"\'a": "á", r"\'e": "é", r"\'i": "í", r"\'o": "ó", r"\'u": "ú", r"\'y": "ý", r"\'c": "ć", r"\'n": "ń",
         r"\'s": "ś", r"\'z": "ź", r"\'A": "Á", r"\'E": "É", r"\'I": "Í", r"\'O": "Ó", r"\'U": "Ú",
         r"\`a": "à", r"\`e": "è", r"\`i": "ì", r"\`o": "ò", r"\`u": "ù", r"\^a": "â", r"\^e": "ê", r"\^i": "î",
         r"\^o": "ô", r"\^u": "û", r"\~n": "ñ", r"\~a": "ã", r"\~o": "õ", r"\~N": "Ñ", r"\c c": "ç", r"\c{c}": "ç",
         r"\c C": "Ç", r"\ss": "ß", r"\o": "ø", r"\O": "Ø", r"\aa": "å", r"\AA": "Å", r"\ae": "æ", r"\AE": "Æ",
         r"\v s": "š", r"\v{s}": "š", r"\v c": "č", r"\v{c}": "č", r"\v z": "ž", r"\v{z}": "ž", r"\v r": "ř",
         r"\v{r}": "ř", r"\v S": "Š", r"\v{S}": "Š", r"\v C": "Č", r"\v{C}": "Č", r"\l": "ł", r"\L": "Ł", r"\i": "ı",
         r"\&": "&", r"\%": "%", r"\$": "$", r"\_": "_", r"\#": "#", "--": "–", r"\textendash": "–",
         r"\textemdash": "—", "~": "\u00a0"}  # kept for reference; delatex() below no longer uses plain replacement



_ACCENT = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304", ".": "\u0307",
           "u": "\u0306", "v": "\u030c", "H": "\u030b", "c": "\u0327", "k": "\u0328", "r": "\u030a", "d": "\u0323",
           "b": "\u0331"}
_LETTER = {"i": "ı", "j": "ȷ", "l": "ł", "L": "Ł", "o": "ø", "O": "Ø", "aa": "å", "AA": "Å", "ae": "æ", "AE": "Æ",
           "oe": "œ", "OE": "Œ", "ss": "ß", "dh": "ð", "DH": "Ð", "th": "þ", "TH": "Þ", "dj": "đ", "DJ": "Đ"}
_SYMBOL = {"textendash": "–", "textemdash": "—", "ldots": "…", "dots": "…", "textellipsis": "…",
           "textquoteright": "’", "textquoteleft": "‘", "textquotedblleft": "“", "textquotedblright": "”",
           "textasciitilde": "~", "textbackslash": "\\", "textregistered": "®", "texttrademark": "™",
           "copyright": "©", "textcopyright": "©", "textdegree": "°", "pounds": "£", "texteuro": "€", "euro": "€",
           "S": "§", "P": "¶", "dag": "†", "ddag": "‡", "LaTeX": "LaTeX", "TeX": "TeX", "BibTeX": "BibTeX",
           "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ",
           "eta": "η", "theta": "θ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
           "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ",
           "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π",
           "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω", "infty": "∞", "times": "×", "pm": "±", "leq": "≤",
           "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "ne": "≠", "approx": "≈", "cdot": "·", "sim": "∼",
           "rightarrow": "→", "to": "→", "leftarrow": "←", "leftrightarrow": "↔", "partial": "∂", "nabla": "∇",
           "degree": "°", "circ": "°", "prime": "′", "ell": "ℓ", "textmu": "µ", "textperthousand": "‰"}
_FONT_ARG = ("textit", "emph", "textbf", "textsc", "textrm", "texttt", "textsf", "textsl", "textup", "textnormal",
             "mathrm", "mathit", "mathbf", "mathsf", "mathtt", "mathcal", "mathbb", "text", "mbox", "hbox", "enquote",
             "uppercase", "lowercase", "MakeUppercase", "MakeLowercase", "textsuperscript", "textsubscript",
             "href", "url", "nolinkurl")


def _accent(mark: str, letter: str) -> str:
    letter = {"\\i": "i", "\\j": "j"}.get(letter, letter)
    return unicodedata.normalize("NFC", letter + _ACCENT[mark])


def delatex(s: str, verbatim: bool = False) -> str:
    """LaTeX text -> plain text. Commands are recognised by their whole name, so \\LaTeX, \\it or \\lambda are
    never mistaken for the letters \\L, \\i and \\l. With verbatim=True (links, DOIs, identifiers) nothing in the
    value is reinterpreted: only escapes and braces are removed."""
    s = str(s or "")
    if verbatim:
        s = re.sub(r"\\(?:url|href|nolinkurl)\s*\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\textasciitilde\s*(\{\})?|\\~\s*\{\}", "~", s)
        s = re.sub(r"\\textunderscore\s*(\{\})?", "_", s)
        s = re.sub(r"\\([&%$#_{}~^])", r"\1", s)
        return re.sub(r"\s+", " ", s.replace("{", "").replace("}", "")).strip()
    # accents: \"u  \"{u}  {\"u}  \'\i  \'{\i}  \v{s}  \v s  \c c
    s = re.sub(r"\\(['`^\"~=.])\s*\{\s*(\\[ij](?![A-Za-z])|[A-Za-z])\s*\}", lambda m: _accent(m.group(1), m.group(2)), s)
    s = re.sub(r"\\(['`^\"~=.])\s*(\\[ij](?![A-Za-z])|[A-Za-z])", lambda m: _accent(m.group(1), m.group(2)), s)
    s = re.sub(r"\\([uvHckrdb])\s*\{\s*(\\[ij](?![A-Za-z])|[A-Za-z])\s*\}", lambda m: _accent(m.group(1), m.group(2)), s)
    s = re.sub(r"\\([uvHckrdb])\s+(\\[ij](?![A-Za-z])|[A-Za-z])", lambda m: _accent(m.group(1), m.group(2)), s)
    # escaped characters
    s = re.sub(r"\\([&%$#_])", lambda m: "\x00" + m.group(1), s)  # \x00 marks a literal sign (kept apart from $ maths)
    s = s.replace("\\{", "\x00(").replace("\\}", "\x00)")
    # mathematics: superscripts and subscripts, then the $ signs go
    def _math(m):
        t = m.group(1)
        t = re.sub(r"\^\s*\{([^{}]*)\}|\^\s*(\w)", lambda x: "<sup>" + (x.group(1) or x.group(2)) + "</sup>", t)
        t = re.sub(r"_\s*\{([^{}]*)\}|_\s*(\w)", lambda x: "<sub>" + (x.group(1) or x.group(2)) + "</sub>", t)
        return t
    s = re.sub(r"\$([^$]*)\$", _math, s)
    # commands that keep their argument
    for _ in range(4):
        s2 = re.sub(r"\\(" + "|".join(_FONT_ARG) + r")\s*\{([^{}]*)\}", r"\2", s)
        if s2 == s:
            break
        s = s2
    # whole-name commands: letters, symbols, then anything else is dropped
    def _cmd(m):
        name = m.group(1)
        if name in _LETTER:
            return _LETTER[name]
        if name in _SYMBOL:
            return _SYMBOL[name] + (" " if m.group(2) and name in ("LaTeX", "TeX", "BibTeX") else "")
        return ""
    s = re.sub(r"\\([A-Za-z]+)(\s*\{\}|\s+)?", _cmd, s)
    s = re.sub(r"\\[,;:! ]", " ", s).replace("\\-", "").replace("\\/", "")
    s = s.replace("---", "—").replace("--", "–").replace("``", "“").replace("''", "”").replace("~", "\u00a0")
    s = s.replace("{", "").replace("}", "").replace("\\", "")
    s = s.replace("\x00(", "{").replace("\x00)", "}").replace("\x00", "")
    return unicodedata.normalize("NFC", re.sub(r"[ \t\r\n]+", " ", s).strip())


def _bib_value(src: str, i: int, macros: Dict[str, str]) -> Tuple[str, int]:
    parts = []
    n = len(src)
    while i < n:
        while i < n and src[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        c = src[i]
        if c == "{":
            depth, j = 0, i
            while j < n:
                if src[j] == "{" and (j == 0 or src[j - 1] != "\\"):
                    depth += 1
                elif src[j] == "}" and src[j - 1] != "\\":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            parts.append(src[i + 1:j])
            i = j + 1
        elif c == '"':
            j, depth = i + 1, 0
            while j < n and not (src[j] == '"' and depth == 0 and src[j - 1] != "\\"):
                depth += src[j] == "{"
                depth -= src[j] == "}"
                j += 1
            parts.append(src[i + 1:j])
            i = j + 1
        else:
            m = re.match(r"[\w\-:.]+", src[i:])
            if not m:
                break
            tok = m.group(0)
            parts.append(macros.get(tok.lower(), tok))
            i += len(tok)
        while i < n and src[i] in " \t\r\n":
            i += 1
        if i < n and src[i] == "#":
            i += 1
            continue
        break
    return "".join(parts), i


def parse_bibtex(text: str) -> List[Dict[str, Any]]:
    macros = {m: m.capitalize() for m in ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                          "dec")}
    out = []
    i = 0
    n = len(text)
    while True:
        m = re.compile(r"@(\w+)\s*([{(])").search(text, i)
        if not m:
            break
        kind = m.group(1).lower()
        i = m.end()
        if kind in ("comment", "preamble"):
            depth, j = 1, i
            while j < n and depth:
                depth += text[j] in "{("
                depth -= text[j] in "})"
                j += 1
            i = j
            continue
        if kind == "string":
            km = re.match(r"\s*([\w\-]+)\s*=\s*", text[i:])
            if km:
                v, j = _bib_value(text, i + km.end(), macros)
                macros[km.group(1).lower()] = v
                i = j
            continue
        km = re.match(r"\s*([^,\s]*)\s*,", text[i:])
        key = ""
        if km:
            key = km.group(1)
            i += km.end()
        fields = {}
        while i < n:
            fm = re.match(r"\s*([\w\-:]+)\s*=\s*", text[i:])
            if not fm:
                end = re.match(r"\s*,?\s*[})]", text[i:])
                if end:
                    i += end.end()
                break
            v, i = _bib_value(text, i + fm.end(), macros)
            fields[fm.group(1).lower()] = v
            cm = re.match(r"\s*,", text[i:])
            if cm:
                i += cm.end()
        out.append(_bib_item(kind, key, fields))
    return out


BIB2CSL = {"article": "article-journal", "book": "book", "mvbook": "book", "inbook": "chapter",
           "incollection": "chapter", "inproceedings": "paper-conference", "conference": "paper-conference",
           "proceedings": "book", "phdthesis": "thesis", "mastersthesis": "thesis", "thesis": "thesis",
           "techreport": "report", "report": "report", "manual": "report", "booklet": "book",
           "unpublished": "manuscript", "online": "webpage", "electronic": "webpage", "www": "webpage",
           "dataset": "dataset", "software": "software", "patent": "patent", "inreference": "entry-encyclopedia",
           "periodical": "periodical", "misc": "document", "newspaper": "article-newspaper", "standard": "standard"}


def _bib_names(s: str) -> List[Dict[str, str]]:
    names = []
    for part in re.split(r"\s+and\s+(?![^{]*\})", s.strip()):
        part = part.strip()
        if not part:
            continue
        if part.startswith("{") and part.endswith("}") and part.count("{") == 1:
            names.append({"literal": delatex(part)})
            continue
        if part.lower() == "others":
            continue
        names.append(parse_name(delatex(part)) if "," in part else _first_last(delatex(part)))
    return [n for n in names if n]


def _first_last(s: str) -> Dict[str, str]:
    w = s.split()
    if len(w) == 1:
        return {"family": w[0]}
    particles = {"van", "von", "de", "der", "den", "da", "di", "du", "la", "le", "del", "dos", "das", "bin", "al", "el"}
    i = len(w) - 1
    while i > 1 and w[i - 1].lower() in particles:
        i -= 1
    return {"family": " ".join(w[i:]), "given": " ".join(w[:i])}


_BIB_VERBATIM = ("doi", "url", "isbn", "issn", "eprint", "pmid", "file", "urldate", "date", "year")


def _bib_item(kind: str, key: str, f: Dict[str, str]) -> Dict[str, Any]:
    ty = BIB2CSL.get(kind, "document")
    if kind == "misc" and (f.get("url") or f.get("howpublished", "").startswith("\\url")):
        ty = "webpage"
    it: Dict[str, Any] = {"type": ty}
    d = lambda k: delatex(f.get(k, ""), k in _BIB_VERBATIM)  # noqa: E731
    it["title"] = d("title")
    if d("subtitle"):
        it["title"] = (it["title"].rstrip(":") + ": " + d("subtitle")) if it["title"] else d("subtitle")
    if f.get("author"):
        it["author"] = _bib_names(f["author"])
    if f.get("editor"):
        it["editor"] = _bib_names(f["editor"])
    cont = d("journal") or d("journaltitle") or d("booktitle") or d("maintitle")
    if cont:
        it["container-title"] = cont
    if d("shortjournal"):
        it["container-title-short"] = d("shortjournal")
    if f.get("date"):
        it["issued"] = parse_date(d("date"))
    elif f.get("year"):
        y = d("year")
        mo = d("month")
        day = d("day")
        ym = re.search(r"\d{4}", y)
        if ym and re.fullmatch(r"\d{1,2}", mo):  # month = {3}
            it["issued"] = {"date-parts": [_valid_parts(ym.group(0), mo, day if re.fullmatch(r"\d{1,2}", day) else None)]}
        elif mo:
            it["issued"] = parse_date(f"{y} {mo} {day}".strip() if re.fullmatch(r"\d{1,2}", day) and not re.search(r"\d", mo)
                                      else f"{y} {mo}")
        else:
            it["issued"] = parse_date(y)
    if f.get("urldate"):
        it["accessed"] = parse_date(d("urldate"))
    for k, ck in (("volume", "volume"), ("publisher", "publisher"), ("edition", "edition"), ("series", "collection-title"),
                  ("doi", "DOI"), ("url", "URL"), ("isbn", "ISBN"), ("issn", "ISSN"), ("abstract", "abstract"),
                  ("note", "note"), ("language", "language"), ("eprint", "number"), ("pmid", "PMID"),
                  ("chapter", "chapter-number"), ("type", "genre")):
        v = d(k)
        if v:
            it[ck] = v
    num = d("number") or d("issue")
    if num:
        it["issue" if ty in ("article-journal", "article-magazine", "article-newspaper") else "number"] = num
    place = d("address") or d("location")
    if place:
        it["publisher-place"] = place
    inst = d("school") or d("institution") or d("organization")
    if inst and not it.get("publisher"):
        it["publisher"] = inst
    if f.get("pages"):
        it["page"] = pages(d("pages"))
    if kind == "phdthesis":
        it.setdefault("genre", "PhD thesis")
    elif kind == "mastersthesis":
        it.setdefault("genre", "Master's thesis")
    if it.get("DOI"):
        it["DOI"] = norm_doi(it["DOI"])
    if f.get("howpublished") and not it.get("URL"):
        m = re.search(r"https?://\S+", f["howpublished"])
        if m:
            it["URL"] = delatex(m.group(0).rstrip("}"), True)
    kw = d("keywords")
    it["_tags"] = [k.strip() for k in re.split(r"[;,]", kw) if k.strip()] if kw else []
    if f.get("file"):
        it["_files"] = [p.split(":")[1] if p.count(":") >= 2 else p for p in f["file"].split(";") if p.strip()]
    it["_key"] = key
    return it


def _latex_escape(s: str) -> str:
    s = str(s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_")):
        s = s.replace(a, b)
    return s


def bib_key(it: Dict[str, Any], used: set) -> str:
    a = it.get("author") or it.get("editor") or [{}]
    fam = a[0].get("family") or a[0].get("literal") or "anon"
    fam = re.sub(r"[^A-Za-z]", "", unicodedata.normalize("NFKD", fam).encode("ascii", "ignore").decode()).lower() or "anon"
    word = next((w for w in re.findall(r"[A-Za-z]{4,}", unicodedata.normalize("NFKD", it.get("title", ""))
                                        .encode("ascii", "ignore").decode())
                 if w.lower() not in {"with", "from", "that", "this", "their", "about", "into", "over"}), "")
    base = f"{fam}{year(it) or 'nd'}{word.lower()}"
    k, n = base, 0
    while k in used:  # smith2020study, ...a to ...z, then ...27, ...28: always ends, however many share a key
        k = base + ("abcdefghijklmnopqrstuvwxyz"[n] if n < 26 else str(n + 1))
        n += 1
    used.add(k)
    return k


CSL2BIB = {"article-journal": "article", "article-magazine": "article", "article-newspaper": "article", "book": "book",
           "chapter": "incollection", "paper-conference": "inproceedings", "thesis": "phdthesis", "report": "techreport",
           "webpage": "online", "dataset": "dataset", "software": "software", "manuscript": "unpublished",
           "patent": "patent"}


def write_bibtex(items: List[Dict[str, Any]]) -> str:
    used: set = set()
    out = []
    for it in items:
        ty = CSL2BIB.get(it.get("type"), "misc")
        if ty == "phdthesis" and "master" in str(it.get("genre", "")).lower():
            ty = "mastersthesis"
        F = []
        add = lambda k, v: F.append(f"  {k} = {{{v}}}") if v not in (None, "") else None  # noqa: E731
        if it.get("author"):
            add("author", " and ".join("{" + n["literal"] + "}" if n.get("literal") else _latex_escape(name_str(n))
                                       for n in it["author"]))
        if it.get("editor"):
            add("editor", " and ".join("{" + n["literal"] + "}" if n.get("literal") else _latex_escape(name_str(n))
                                       for n in it["editor"]))
        add("title", "{" + _latex_escape(it.get("title", "")) + "}" if it.get("title") else "")
        if ty == "article":
            add("journal", _latex_escape(it.get("container-title", "")))
        elif it.get("container-title"):
            add("booktitle", _latex_escape(it["container-title"]))
        add("year", year(it))
        try:
            m = it["issued"]["date-parts"][0][1]
            add("month", ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"][m - 1])
            add("day", it["issued"]["date-parts"][0][2])
        except (KeyError, IndexError, TypeError):
            pass
        add("volume", it.get("volume"))
        add("number", it.get("issue") or it.get("number"))
        add("pages", pages(it.get("page", "")).replace("-", "--"))
        if ty in ("phdthesis", "mastersthesis"):
            add("school", _latex_escape(it.get("publisher", "")))
        elif ty == "techreport":
            add("institution", _latex_escape(it.get("publisher", "")))
        else:
            add("publisher", _latex_escape(it.get("publisher", "")))
        add("address", _latex_escape(it.get("publisher-place", "")))
        add("edition", it.get("edition"))
        add("series", _latex_escape(it.get("collection-title", "")))
        add("doi", it.get("DOI"))
        add("url", it.get("URL"))
        add("urldate", date_str(it.get("accessed", {}), "-"))
        add("isbn", it.get("ISBN"))
        add("issn", it.get("ISSN"))
        add("abstract", _latex_escape(it.get("abstract", "")))
        tags = (it.get("_meta", {}) or {}).get("tags", [])
        add("keywords", ", ".join(tags))
        add("note", _latex_escape(it.get("note", "")))
        out.append(f"@{ty}{{{bib_key(it, used)},\n" + ",\n".join(F) + "\n}")
    return "\n\n".join(out) + "\n"


# ====================================================================== EndNote XML
EN2CSL = {"journal article": "article-journal", "electronic article": "article-journal", "book": "book",
          "edited book": "book", "electronic book": "book", "book section": "chapter",
          "electronic book section": "chapter", "conference paper": "paper-conference",
          "conference proceedings": "paper-conference", "thesis": "thesis", "report": "report",
          "government document": "report", "web page": "webpage", "newspaper article": "article-newspaper",
          "magazine article": "article-magazine", "dataset": "dataset", "unpublished work": "manuscript",
          "manuscript": "manuscript", "statute": "legislation", "case": "legal_case", "patent": "patent",
          "film or broadcast": "motion_picture", "computer program": "software", "standard": "standard",
          "encyclopedia": "entry-encyclopedia", "dictionary": "entry-dictionary", "generic": "document",
          "personal communication": "personal_communication", "online multimedia": "webpage", "blog": "post-weblog"}
EN_NUM = {17: "article-journal", 6: "book", 28: "book", 5: "chapter", 47: "paper-conference", 10: "paper-conference",
          32: "thesis", 27: "report", 12: "webpage", 23: "article-newspaper", 19: "article-magazine", 59: "dataset",
          34: "manuscript", 25: "patent", 9: "software", 13: "document", 31: "legislation", 7: "legal_case"}


def _txt(e) -> str:
    return re.sub(r"\s+", " ", "".join(e.itertext())).strip() if e is not None else ""


def parse_endnote_xml(text: str) -> List[Dict[str, Any]]:
    text = re.sub(r"^\ufeff", "", text)
    if re.search(r"<!ENTITY|<!DOCTYPE[^>]*\[", text[:200000], re.I):
        # reference files never define their own XML entities; files that do are refused (entity-expansion attacks)
        raise ValueError("The EndNote XML file could not be read: it contains entity definitions, which are not allowed.")
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as e:
        raise ValueError(f"The EndNote XML file could not be read: {e}")
    out = []
    for rec in root.iter("record"):
        rt = rec.find("ref-type")
        name = (rt.get("name") or "").lower() if rt is not None else ""
        try:
            num = int(_txt(rt))
        except (TypeError, ValueError):
            num = 0
        ty = EN2CSL.get(name) or EN_NUM.get(num, "article-journal")
        it: Dict[str, Any] = {"type": ty}
        f = lambda path: _txt(rec.find(path))  # noqa: E731
        au = [parse_name(_txt(a)) for a in rec.findall("contributors/authors/author")]
        if au:
            it["author"] = au
        ed = [parse_name(_txt(a)) for a in rec.findall("contributors/secondary-authors/author")]
        if ed:
            it["editor"] = ed
        if (name == "edited book" or num == 28) and au and not ed:  # an edited book: the people named are its editors
            it["editor"] = it.pop("author")
        it["title"] = f("titles/title")
        cont = f("titles/secondary-title") or f("periodical/full-title")
        if ty == "book":
            if cont:
                it["collection-title"] = cont
        elif cont:
            it["container-title"] = cont
        if f("titles/tertiary-title") and ty != "book":
            it["collection-title"] = f("titles/tertiary-title")
        if f("periodical/abbr-1") or f("titles/alt-title"):
            it["container-title-short"] = f("periodical/abbr-1") or f("titles/alt-title")
        y = f("dates/year")
        pd_ = f("dates/pub-dates/date")
        if y:
            it["issued"] = parse_date(f"{y} {pd_}") if pd_ and not re.search(r"\d{4}", pd_) else parse_date(y)
        for path, key in (("volume", "volume"), ("number", "issue"), ("publisher", "publisher"),
                          ("pub-location", "publisher-place"), ("edition", "edition"), ("abstract", "abstract"),
                          ("notes", "note"), ("language", "language"), ("work-type", "genre")):
            v = f(path)
            if v:
                it[key] = v
        if ty not in ("article-journal", "article-magazine", "article-newspaper") and it.get("issue"):
            it["number"] = it.pop("issue")
        if f("pages"):
            it["page"] = pages(f("pages"))
        sn = f("isbn")
        if sn:
            it["ISBN" if ty in ("book", "chapter") else "ISSN"] = sn
        doi = f("electronic-resource-num")
        if doi:
            it["DOI"] = norm_doi(doi)
        urls = [_txt(u) for u in rec.findall("urls/related-urls/url")] + [_txt(u) for u in rec.findall("urls/web-urls/url")]
        if urls:
            it["URL"] = urls[0]
        if not it.get("DOI"):
            for u in urls:
                if "doi.org/" in u:
                    it["DOI"] = norm_doi(u)
        it["_tags"] = [_txt(k) for k in rec.findall("keywords/keyword") if _txt(k)]
        out.append(it)
    return out


# ====================================================================== EndNote tagged (.enw) and PubMed (.nbib)
ENW = {"%0": "type", "%A": "author", "%E": "editor", "%T": "title", "%J": "journal", "%B": "container", "%D": "year",
       "%V": "volume", "%N": "issue", "%P": "page", "%I": "publisher", "%C": "publisher-place", "%@": "isbn",
       "%R": "DOI", "%U": "URL", "%X": "abstract", "%K": "keywords", "%Z": "note", "%7": "edition", "%S": "series",
       "%8": "date"}


def parse_enw(text: str) -> List[Dict[str, Any]]:
    out = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        rec: Dict[str, List[str]] = {}
        for line in block.split("\n"):
            m = re.match(r"^(%\S)\s+(.*)$", line)
            if m and m.group(1) in ENW:
                rec.setdefault(ENW[m.group(1)], []).append(m.group(2).strip())
        if not rec:
            continue
        g = lambda k: rec.get(k, [""])[0]  # noqa: E731
        ty = EN2CSL.get(g("type").lower(), "article-journal")
        it: Dict[str, Any] = {"type": ty, "title": g("title")}
        if rec.get("author"):
            it["author"] = [parse_name(a) for a in rec["author"]]
        if rec.get("editor"):
            it["editor"] = [parse_name(a) for a in rec["editor"]]
        if g("type").lower() == "edited book" and it.get("author") and not it.get("editor"):
            it["editor"] = it.pop("author")
        cont = g("journal") or g("container")
        if cont:
            it["container-title"] = cont
        if g("year"):
            it["issued"] = parse_date(g("year") + (" " + g("date") if g("date") else ""))
        for k in ("volume", "issue", "publisher", "publisher-place", "URL", "abstract", "note", "edition"):
            if g(k):
                it[k] = g(k)
        if g("page"):
            it["page"] = pages(g("page"))
        if g("DOI"):
            it["DOI"] = norm_doi(g("DOI"))
        if g("isbn"):
            it["ISBN" if ty in ("book", "chapter") or len(re.sub(r"[^0-9Xx]", "", g("isbn"))) >= 10 else "ISSN"] = g("isbn")
        if g("series"):
            it["collection-title"] = g("series")
        it["_tags"] = [k for kw in rec.get("keywords", []) for k in re.split(r"[;\n]", kw) if k.strip()]
        out.append(it)
    return out


RW2CSL = {"journal article": "article-journal", "journal, electronic": "article-journal", "magazine article": "article-magazine",
          "newspaper article": "article-newspaper", "book, whole": "book", "book, edited": "book", "book, section": "chapter",
          "book section": "chapter", "conference proceedings": "paper-conference", "dissertation/thesis": "thesis",
          "dissertation": "thesis", "thesis": "thesis", "report": "report", "web page": "webpage", "generic": "document",
          "patent": "patent", "unpublished material": "manuscript", "computer program": "software", "abstract": "article-journal"}


def parse_refworks(text: str) -> List[Dict[str, Any]]:
    """RefWorks tagged format (RT, A1, T1, JF, YR, VO, IS, SP, OP, ...), as exported by Google Scholar and RefWorks."""
    out = []
    for block in re.split(r"\n(?=RT )", "\n" + text.replace("\r", "")):
        rec: Dict[str, List[str]] = {}
        last = None
        for line in block.split("\n"):
            m = re.match(r"^([A-Z][A-Z0-9]) (.*)$", line)
            if m:
                last = m.group(1)
                rec.setdefault(last, []).append(m.group(2).strip())
            elif last and line.strip() and last in ("AB", "NO", "T1"):
                rec[last][-1] += " " + line.strip()
        if "RT" not in rec:
            continue
        g = lambda *ks: next((rec[k][0] for k in ks if rec.get(k) and rec[k][0]), "")  # noqa: E731
        ty = RW2CSL.get(g("RT").lower(), "article-journal")
        it: Dict[str, Any] = {"type": ty, "title": g("T1", "T2") if ty != "chapter" else g("T1")}
        if rec.get("A1"):
            it["author"] = [parse_name(a) for a in rec["A1"]]
        if rec.get("A2"):
            it["editor"] = [parse_name(a) for a in rec["A2"]]
        cont = g("JF", "JO") or (g("T2") if ty in ("chapter", "paper-conference") else "")
        if cont:
            it["container-title"] = cont
        if g("JA"):
            it["container-title-short"] = g("JA")
        if g("YR", "FD"):
            it["issued"] = parse_date((g("YR") + " " + g("FD")).strip() if g("YR") and g("FD") and g("YR") not in g("FD") else g("FD", "YR"))
        for k, f in (("VO", "volume"), ("IS", "issue"), ("PB", "publisher"), ("PP", "publisher-place"), ("UL", "URL"),
                     ("AB", "abstract"), ("NO", "note"), ("ED", "edition")):
            if g(k):
                it[f] = g(k)
        sp, op = g("SP"), g("OP")
        if sp:
            it["page"] = pages(sp + ("-" + op if op and op != sp and "-" not in sp else ""))
        if g("DO"):
            it["DOI"] = norm_doi(g("DO"))
        if g("SN"):
            it["ISBN" if ty in ("book", "chapter") else "ISSN"] = g("SN")
        if g("T3"):
            it["collection-title"] = g("T3")
        it["_tags"] = [k.strip() for kw in rec.get("K1", []) for k in re.split(r"[;\n]", kw) if k.strip()]
        out.append(it)
    return out


def _pubmed_short_name(a: str) -> Dict[str, str]:
    """PubMed's short author form: surname first, then initials ('Smith JA', 'van der Berg K', 'Smith JA Jr')."""
    w = a.split()
    suffix = ""
    if len(w) > 2 and re.fullmatch(r"(Jr|Sr|2nd|3rd|II|III|IV)\.?", w[-1]):
        suffix = w.pop()
    if len(w) > 1 and re.fullmatch(r"[A-Z]{1,4}", w[-1]):
        n = {"family": " ".join(w[:-1]), "given": " ".join(w[-1])}
        if suffix:
            n["suffix"] = suffix
        return n
    return parse_name(a) if "," in a else _first_last(a)


def parse_pubmed(text: str) -> List[Dict[str, Any]]:
    out = []
    for block in re.split(r"\n\s*\n(?=PMID-)", text.replace("\r", "").strip()):
        rec: Dict[str, List[str]] = {}
        last = None
        for line in block.split("\n"):
            m = re.match(r"^([A-Z]{2,4})\s*- (.*)$", line)
            if m:
                last = m.group(1)
                rec.setdefault(last, []).append(m.group(2).strip())
            elif last and line.startswith("      "):
                rec[last][-1] += " " + line.strip()
        if not rec:
            continue
        g = lambda k: rec.get(k, [""])[0]  # noqa: E731
        it: Dict[str, Any] = {"type": "article-journal", "title": g("TI").rstrip(".")}
        if rec.get("FAU"):
            it["author"] = [parse_name(a) if "," in a else _first_last(a) for a in rec["FAU"]]
        else:
            it["author"] = [_pubmed_short_name(a) for a in rec.get("AU", [])]
        it["author"] += [{"literal": c} for c in rec.get("CN", []) if c]
        it["container-title"] = g("JT")
        if g("TA"):
            it["container-title-short"] = g("TA")
        if g("DP"):
            it["issued"] = parse_date(g("DP"))
        for k, ck in (("VI", "volume"), ("IP", "issue"), ("AB", "abstract"), ("PMID", "PMID"), ("LA", "language")):
            if g(k):
                it[ck] = g(k)
        if g("PG"):
            p = pages(g("PG"))
            m = re.match(r"^(\d+)-(\d+)$", p)
            if m and len(m.group(2)) < len(m.group(1)):
                p = f"{m.group(1)}-{m.group(1)[:len(m.group(1)) - len(m.group(2))]}{m.group(2)}"
            it["page"] = p
        for aid in rec.get("AID", []) + rec.get("LID", []):
            if aid.endswith("[doi]"):
                it["DOI"] = aid.replace("[doi]", "").strip()
        if g("PMC"):
            it["PMCID"] = g("PMC")
        it["_tags"] = [m.lstrip("*") for m in rec.get("MH", [])] + rec.get("OT", [])
        out.append(it)
    return out


# ====================================================================== CSL-JSON
def parse_csljson(text: str) -> List[Dict[str, Any]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"The JSON file could not be read: {e}")
    if isinstance(data, dict):
        data = data.get("items") or [data]
    out = []
    for d in data:
        if not isinstance(d, dict):
            continue
        it = {k: v for k, v in d.items() if k not in ("id", "citation-key", "_meta")}
        for k in ("issued", "accessed"):
            if isinstance(it.get(k), str):
                it[k] = parse_date(it[k])
        it["_tags"] = [t if isinstance(t, str) else t.get("tag", "") for t in d.get("tags", []) if t] \
            if isinstance(d.get("tags"), list) else []
        it.pop("tags", None)
        if it.get("DOI"):
            it["DOI"] = norm_doi(it["DOI"])
        out.append(it)
    return out


def write_csljson(items: List[Dict[str, Any]]) -> str:
    out = []
    for it in items:
        d = {k: v for k, v in it.items() if not k.startswith("_")}
        d["id"] = str(it.get("id", len(out) + 1))
        out.append(d)
    return json.dumps(out, ensure_ascii=False, indent=1)
