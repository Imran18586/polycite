"""Formatting a Word document: placeholders such as {Smith, 2020} become citations in the chosen style, and a
reference list is added. The original file is never changed; a new .docx is written.

Placeholder syntax (several citations are separated by ';'):
  {Smith, 2020}                     (Smith, 2020)
  {Smith, 2020, p. 45}              with a page or other locator
  {see Smith, 2020; Lee & Park, 2019a}
  {!Smith, 2020}                    narrative: Smith (2020)
  {-Smith, 2020}                    year only: (2020)
  {Smith, 2020 #12} or {#12}        exact record number from PolyCite (Copy placeholder)
  {Bibliography} or {References}    where the reference list goes (otherwise it is added at the end)

The XML is edited as text so that everything else in the document (styles, tables, images, comments, tracked
changes) stays exactly as it was. A placeholder may be split over several runs; the text of those runs is joined.

Placeholders are read in the main text and also in footnotes, endnotes, headers and footers. Citations written in a
footnote are numbered where the footnote's number stands in the text, as Word numbers them.
"""
from __future__ import annotations

import html
import io
import re
import zipfile
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

W_T = re.compile(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>|<w:t(?:\s[^>]*)?/>", re.S)
P_END = re.compile(r"</w:p>")
BIB_WORDS = ("bibliography", "references", "reference list", "works cited")
LOCATOR_WORDS = {"p": "page", "pp": "page", "page": "page", "pages": "page", "chap": "chapter", "ch": "chapter",
                 "chapter": "chapter", "sec": "section", "section": "section", "para": "paragraph",
                 "fig": "figure", "figure": "figure", "vol": "volume", "no": "issue", "line": "line", "l": "line",
                 "n": "note", "note": "note", "table": "table", "app": "appendix"}


# ====================================================================== scanning
def _text_nodes(xml: str):
    """All <w:t> nodes with their positions; paragraph index increases at every </w:p>."""
    ends = [m.end() for m in P_END.finditer(xml)]
    nodes, pi = [], 0
    for m in W_T.finditer(xml):
        while pi < len(ends) and ends[pi] <= m.start():
            pi += 1
        if m.group(0).endswith("/>"):
            continue
        nodes.append({"start": m.start(1), "end": m.end(1), "text": html.unescape(m.group(1)), "para": pi,
                      "tag_start": m.start(), "tag_end": m.end()})
    return nodes


def parse_cite(s: str) -> Optional[Dict[str, Any]]:
    s = s.strip()
    if not s:
        return None
    c: Dict[str, Any] = {"raw": s, "narrative": False, "suppress": False}
    if s[0] in "!-":
        c["narrative"], c["suppress"] = s[0] == "!", s[0] == "-"
        s = s[1:].strip()
    m = re.search(r"#\s*(\d+)\s*$", s)
    if m:
        c["rec"] = int(m.group(1))
        s = s[:m.start()].strip().rstrip(",")
    pm = re.match(r"^((?:(?:see|cf\.|e\.g\.,?|i\.e\.,?|also|as cited in|for example|compare|see also|but see)\s+)+)", s, re.I)
    if pm:
        c["prefix"] = pm.group(1).strip()
        s = s[pm.end():]
    ym = re.search(r"(?:^|[\s,(])((?:1[5-9]|20)\d\d[a-z]?|n\.\s?d\.|in press|forthcoming)(?=$|[\s,;)])", s, re.I)
    if ym:
        c["year"] = ym.group(1).lower().replace(" ", "")
        author = s[:ym.start(1)].strip().rstrip(",(").strip()
        if re.search(r"[:=<>+*/\\|^~@$%\[\]{}#]", author) or len(author) > 120:
            return None  # mathematics or other text in braces, such as {y : y > 2020}: not a citation
        rest = s[ym.end(1):].strip().lstrip(",)").strip()
        if rest:
            c["locator"] = rest
        if author:
            c["author"] = author
    elif "rec" not in c:
        return None
    if c.get("locator"):
        lm = re.match(r"^([A-Za-z]+)\.?\s*(.+)$", c["locator"])
        if lm and lm.group(1).lower() in LOCATOR_WORDS:
            c["label"], c["locator_value"] = LOCATOR_WORDS[lm.group(1).lower()], lm.group(2).strip()
        else:
            c["label"], c["locator_value"] = "page", c["locator"]
    return c



MAX_PART = 150 * 1024 * 1024   # one XML part of a document, unpacked
MAX_TOTAL = 600 * 1024 * 1024  # the whole document, unpacked
BIB_RE = re.compile(r"\s*\{\s*(bibliography|references|reference list|works cited)\s*\}\s*", re.I)
NOTE_PARTS = (("word/footnotes.xml", "footnote"), ("word/endnotes.xml", "endnote"))


def _open(data: bytes) -> zipfile.ZipFile:
    """Open a .docx, refusing files that unpack to an unreasonable size (a few kilobytes can hide gigabytes)."""
    z = zipfile.ZipFile(io.BytesIO(data))
    infos = z.infolist()
    if "word/document.xml" not in z.namelist():
        raise ValueError("This is not a Word document (.docx). In Word, use File > Save As > Word Document.")
    if sum(i.file_size for i in infos) > MAX_TOTAL or any(
            i.file_size > MAX_PART for i in infos if i.filename.endswith((".xml", ".rels"))):
        raise ValueError("This document is too large to format (its contents unpack to more than PolyCite accepts).")
    return z


def _other_parts(names) -> List[str]:
    """Footnotes, endnotes, then headers and footers: the parts besides the main text that can hold placeholders."""
    out = [n for n, _ in NOTE_PARTS if n in names]
    out += sorted(n for n in names if re.fullmatch(r"word/(header|footer)\d*\.xml", n))
    return out


def _find(xml: str):
    """Placeholders of one XML part: (nodes, paragraphs, placeholders, paragraph index of {Bibliography} or None)."""
    nodes = _text_nodes(xml)
    paras: Dict[int, List[int]] = {}
    for k, n in enumerate(nodes):
        paras.setdefault(n["para"], []).append(k)
    found, bib_para = [], None
    for pi, ks in paras.items():
        text = "".join(nodes[k]["text"] for k in ks)
        if BIB_RE.fullmatch(text):
            bib_para = pi
            continue
        for m in re.finditer(r"\{([^{}]{1,600})\}", text):
            inner = m.group(1)
            cites = [parse_cite(x) for x in re.split(r";", inner)]
            if not cites or any(c is None for c in cites):
                continue
            pos, where = 0, nodes[ks[0]]["start"]
            for k in ks:  # the text node in which the placeholder starts: its place in the document
                if pos <= m.start() < pos + len(nodes[k]["text"]):
                    where = nodes[k]["start"]
                    break
                pos += len(nodes[k]["text"])
            found.append({"para": pi, "start": m.start(), "end": m.end(), "raw": m.group(0), "cites": cites,
                          "_where": where})
    return nodes, paras, found, bib_para


def _note_of(xml: str, pos: int, kind: str) -> Optional[int]:
    """The id of the footnote or endnote that contains position pos."""
    s = max(xml.rfind(f"<w:{kind} ", 0, pos), xml.rfind(f"<w:{kind}>", 0, pos))
    m = re.match(r'<w:%s\b[^>]*\bw:id="(-?\d+)"' % kind, xml[s:s + 300]) if s >= 0 else None
    return int(m.group(1)) if m else None


def _scan_all(z: zipfile.ZipFile):
    """Every part with its placeholders, and all placeholders in reading order."""
    names = z.namelist()
    doc = z.read("word/document.xml").decode("utf-8")
    parts = {"word/document.xml": (doc,) + _find(doc)}
    for name in _other_parts(names):
        x = z.read(name).decode("utf-8")
        parts[name] = (x,) + _find(x)
    ordered = []
    for name, (xml, nodes, paras, found, _bib) in parts.items():
        kind = dict(NOTE_PARTS).get(name)
        for idx, ph in enumerate(found):
            ph["part"] = name
            if name == "word/document.xml":
                key = (0, ph["_where"], 0, ph["start"])
            elif kind:  # a note is read where its number stands in the main text
                nid = _note_of(xml, ph["_where"], kind)
                m = re.search(r'<w:%sReference\b[^>]*\bw:id="%s"' % (kind, nid), doc) if nid is not None else None
                key = (0, m.start(), 1, idx) if m else (1, 0, 0, idx)
            else:  # headers and footers come after the text
                key = (2, sorted(parts).index(name), 0, idx)
            ph["_key"] = key
            ordered.append(ph)
    ordered.sort(key=lambda ph: ph["_key"])
    return parts, ordered


def scan(data: bytes) -> Dict[str, Any]:
    with _open(data) as z:
        parts, ordered = _scan_all(z)
    where = {"word/footnotes.xml": "footnote", "word/endnotes.xml": "endnote"}
    out = []
    for ph in ordered:
        o = {k: v for k, v in ph.items() if not k.startswith("_") and k != "part"}
        o["where"] = where.get(ph["part"], "text" if ph["part"] == "word/document.xml" else "header or footer")
        out.append(o)
    return {"placeholders": out, "has_bib_placeholder": parts["word/document.xml"][4] is not None}


# ====================================================================== citeproc HTML -> runs
class _Seg(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.st = []
        self.out: List[Tuple[str, Dict[str, bool]]] = []
        self.tab = False

    def _fmt(self):
        f: Dict[str, bool] = {}
        for s in self.st:
            f.update(s)
        return f

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        style = (a.get("style") or "").replace(" ", "").lower()
        cls = a.get("class") or ""
        f: Dict[str, bool] = {}
        if tag in ("i", "em") or "font-style:italic" in style:
            f["i"] = True
        if "font-style:normal" in style:
            f["i"] = False
        if tag in ("b", "strong") or "font-weight:bold" in style:
            f["b"] = True
        if tag == "sup":
            f["sup"] = True
        if tag == "sub":
            f["sub"] = True
        if "small-caps" in style:
            f["sc"] = True
        if "text-decoration:underline" in style or tag == "u":
            f["u"] = True
        if tag == "div" and "csl-right-inline" in cls:
            self.out.append(("\t", {}))
        if tag == "br":
            self.out.append(("\n", {}))
            return
        self.st.append(f)

    def handle_endtag(self, tag):
        if tag != "br" and self.st:
            self.st.pop()

    def handle_data(self, data):
        if data:
            self.out.append((data, self._fmt()))


def segments(htm: str) -> List[Tuple[str, Dict[str, bool]]]:
    p = _Seg()
    p.feed(htm or "")
    out = []
    for t, f in p.out:
        t = re.sub(r"[ \t\r\n]+", " ", t) if t != "\t" else t
        if out and out[-1][1] == f and t != "\t" and out[-1][0] != "\t":
            out[-1] = (out[-1][0] + t, f)
        elif t:
            out.append((t, f))
    while out and out[0][0].strip() == "" and out[0][0] != "\t":
        out.pop(0)
    while out and out[-1][0].strip() == "":
        out.pop()
    if out and out[0][0] != "\t":
        out[0] = (out[0][0].lstrip(), out[0][1])
    if out:
        out[-1] = (out[-1][0].rstrip(), out[-1][1])
    return out


def _esc(t: str) -> str:
    return html.escape(t, quote=False)


def _rpr(base: str, f: Dict[str, bool]) -> str:
    """Run properties: the surrounding run's properties plus italic/bold/superscript from the style."""
    inner = re.sub(r"^<w:rPr>|</w:rPr>$", "", base or "")
    for tag in ("i", "b", "smallCaps", "u", "vertAlign"):
        if (tag == "i" and "i" in f) or (tag == "b" and "b" in f) or (tag == "smallCaps" and f.get("sc")) or \
                (tag == "u" and f.get("u")) or (tag == "vertAlign" and (f.get("sup") or f.get("sub"))):
            inner = re.sub(rf"<w:{tag}(?:\s[^>]*)?/>", "", inner)
            if tag == "i":
                inner = re.sub(r"<w:iCs(?:\s[^>]*)?/>", "", inner)
    add = ""
    if "b" in f:
        add += "<w:b/>" if f["b"] else '<w:b w:val="0"/>'
    if "i" in f:
        add += "<w:i/>" if f["i"] else '<w:i w:val="0"/>'
    if f.get("sc"):
        add += "<w:smallCaps/>"
    if f.get("u"):
        add += '<w:u w:val="single"/>'
    if f.get("sup"):
        add += '<w:vertAlign w:val="superscript"/>'
    elif f.get("sub"):
        add += '<w:vertAlign w:val="subscript"/>'
    # Word expects a fixed order inside rPr; style/fonts first, then b/i, then the rest. Put additions after rStyle/rFonts.
    m = re.match(r"((?:<w:rStyle[^>]*/>)?(?:<w:rFonts[^>]*/>)?)(.*)$", inner, re.S)
    inner = (m.group(1) + add + m.group(2)) if m else add + inner
    return f"<w:rPr>{inner}</w:rPr>" if inner else ""


def runs_xml(segs: List[Tuple[str, Dict[str, bool]]], base_rpr: str = "") -> str:
    out = []
    for t, f in segs:
        if t == "\t":
            out.append(f"<w:r>{_rpr(base_rpr, {})}<w:tab/></w:r>")
            continue
        out.append(f'<w:r>{_rpr(base_rpr, f)}<w:t xml:space="preserve">{_esc(t)}</w:t></w:r>')
    return "".join(out)


# ====================================================================== writing
def _run_props_before(xml: str, pos: int) -> str:
    """The <w:rPr> of the run that contains position pos."""
    rs = max(xml.rfind("<w:r>", 0, pos), xml.rfind("<w:r ", 0, pos))
    if rs < 0:
        return ""
    seg = xml[rs:pos]
    m = re.search(r"<w:rPr>.*?</w:rPr>", seg, re.S)
    return m.group(0) if m else ""


def _para_bounds(xml: str, pos: int) -> Tuple[int, int]:
    """Start and end of the innermost paragraph around pos."""
    s1, s2 = xml.rfind("<w:p>", 0, pos), xml.rfind("<w:p ", 0, pos)
    s = max(s1, s2)
    e = xml.find("</w:p>", pos)
    return s, e + len("</w:p>")


FOOTNOTES_EMPTY = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                   '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<w:footnote w:type="separator" w:id="-1"><w:p><w:pPr><w:spacing w:after="0" w:line="240" '
                   'w:lineRule="auto"/></w:pPr><w:r><w:separator/></w:r></w:p></w:footnote>'
                   '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:pPr><w:spacing w:after="0" '
                   'w:line="240" w:lineRule="auto"/></w:pPr><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
                   '</w:footnotes>')


def _replace(xml: str, nodes, paras, phs, counter, new_notes: List[str]) -> List[Tuple[int, int, str]]:
    """The edits (start, end, replacement) that put each placeholder's citation into one XML part. counter is the
    next footnote number as a one-item list, or None in parts where a citation cannot become a footnote."""
    edits: List[Tuple[int, int, str]] = []
    inserts: Dict[int, List[Tuple[int, int, str]]] = {}  # node index -> [(from, to, runs to insert)] in node text
    for ph in phs:
        cit = ph["_cit"]
        ks = paras[ph["para"]]
        pos, spans = 0, []
        for k in ks:
            L = len(nodes[k]["text"])
            a_, b_ = max(ph["start"], pos), min(ph["end"], pos + L)
            if a_ < b_:
                spans.append((k, a_ - pos, b_ - pos))
            pos += L
        if not spans:
            continue
        segs = segments(cit.get("html", ""))
        base = _run_props_before(xml, nodes[spans[0][0]]["tag_start"])
        as_note = bool(cit.get("note")) and counter is not None
        if as_note:
            fid = counter[0]
            counter[0] += 1
            new_notes.append(f'<w:footnote w:id="{fid}"><w:p><w:pPr><w:pStyle w:val="FootnoteText"/></w:pPr>'
                             f'<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/><w:vertAlign w:val="superscript"/>'
                             f'</w:rPr><w:footnoteRef/></w:r><w:r><w:t xml:space="preserve"> </w:t></w:r>'
                             f'{runs_xml(segs)}</w:p></w:footnote>')
            ins = (f'<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/><w:vertAlign w:val="superscript"/></w:rPr>'
                   f'<w:footnoteReference w:id="{fid}"/></w:r>')
        else:
            ins = runs_xml(segs, base)
        if cit.get("pre"):  # narrative citation: the author's name as normal text before the citation
            ins = runs_xml(segments(cit["pre"]), base) + ("" if as_note or cit.get("glue") else
                                                         f'<w:r>{base}<w:t xml:space="preserve"> </w:t></w:r>') + ins
        glue = (as_note or cit.get("glue")) and not cit.get("pre")
        punct = ""
        if as_note:  # footnote numbers go after a following full stop or comma
            pos2 = 0
            for k in ks:
                L = len(nodes[k]["text"])
                if pos2 <= ph["end"] < pos2 + L:
                    off = ph["end"] - pos2
                    nxt = nodes[k]["text"][off:off + 1]
                    if nxt in ".,;:" and nxt:
                        punct = nxt
                        inserts.setdefault(k, []).append((off, off + 1, "", False))
                    break
                pos2 += L
        for idx, (k, a_, b_) in enumerate(spans):
            run_insert = (_esc(punct) + "</w:t></w:r>" + ins + "<w:r>" + base + '<w:t xml:space="preserve">') if idx == 0 else ""
            inserts.setdefault(k, []).append((a_, b_, run_insert, glue and idx == 0))
            if glue and idx == 0 and a_ == 0:
                prev = [q for q in ks if q < k]
                if prev:
                    inserts.setdefault(prev[-1], []).append((None, None, "", True))
    for k, parts in inserts.items():
        n = nodes[k]
        t, cur, out = n["text"], 0, []
        strip_end = any(a_ is None for a_, _, _, _ in parts)
        parts = [p_ for p_ in parts if p_[0] is not None]
        for a_, b_, run_insert, glue in sorted(parts, key=lambda x: x[0]):
            chunk = t[cur:a_]
            out.append(_esc(chunk.rstrip() if glue else chunk))
            out.append(run_insert)
            cur = b_
        tail = t[cur:]
        out.append(_esc(tail.rstrip() if strip_end and not parts else tail))
        edits.append((n["start"], n["end"], "".join(out)))
        if "xml:space" not in xml[n["tag_start"]:n["start"]]:
            edits.append((n["tag_start"], n["start"], '<w:t xml:space="preserve">'))
    return edits


def write(data: bytes, citations: List[Dict[str, Any]], bibliography: List[str], options: Dict[str, Any]) -> bytes:
    """citations: one per placeholder in scan order: {'html': ..., 'note': bool}.
    bibliography: list of entry HTML strings from citeproc. options: heading, hanging, line spacing, entry spacing,
    second_field (numeric styles with [1] labels)."""
    zin = _open(data)
    files = {n: zin.read(n) for n in zin.namelist()}
    parts, ordered = _scan_all(zin)
    if len(ordered) != len(citations):
        raise ValueError("The document changed while it was being formatted. Scan it again.")
    for ph, cit in zip(ordered, citations):
        ph["_cit"] = cit
    xml, nodes, paras, _doc_found, bib_para = parts["word/document.xml"]
    has_bib_placeholder = bib_para is not None

    foot_xml = files.get("word/footnotes.xml", b"").decode("utf-8") if "word/footnotes.xml" in files else None
    next_fn = 1
    if foot_xml:
        ids = [int(x) for x in re.findall(r'<w:footnote\b[^>]*w:id="(-?\d+)"', foot_xml)]
        next_fn = max([0] + ids) + 1
    new_notes: List[str] = []

    # the other parts first: citations written inside footnotes, endnotes, headers and footers become ordinary text
    # there (a footnote cannot hold another footnote), exactly where the placeholder stood
    for name, (pxml, pnodes, pparas, pfound, _b) in parts.items():
        if name == "word/document.xml" or not pfound:
            continue
        pedits = _replace(pxml, pnodes, pparas, pfound, None, new_notes)
        for s, e, rep in sorted(pedits, key=lambda x: (x[0], x[1]), reverse=True):
            pxml = pxml[:s] + rep + pxml[e:]
        files[name] = pxml.encode("utf-8")
        if name == "word/footnotes.xml":
            foot_xml = pxml
    counter = [next_fn]
    edits = _replace(xml, nodes, paras, _doc_found, counter, new_notes)

    # bibliography paragraphs
    bib_xml = ""
    if bibliography:
        hang = options.get("hanging", True)
        second = options.get("second_field", False)
        ls = float(options.get("linespacing", 1) or 1)
        es = float(options.get("entryspacing", 1) or 1)
        ppr = "<w:pPr>"
        if second:
            ppr += '<w:tabs><w:tab w:val="left" w:pos="567"/></w:tabs>'
        ppr += f'<w:spacing w:after="{int(120 * es)}" w:line="{int(240 * ls)}" w:lineRule="auto"/>'
        if second:
            ppr += '<w:ind w:left="567" w:hanging="567"/>'
        elif hang:
            ppr += '<w:ind w:left="720" w:hanging="720"/>'
        ppr += "</w:pPr>"
        bib_xml = "".join(f"<w:p>{ppr}{runs_xml(segments(e))}</w:p>" for e in bibliography)
    bib_done = False
    if has_bib_placeholder and bib_xml:
        for pi, ks in paras.items():
            text = "".join(nodes[k]["text"] for k in ks)
            if BIB_RE.fullmatch(text):
                s, e = _para_bounds(xml, nodes[ks[0]]["start"])
                edits.append((s, e, bib_xml))
                bib_done = True
                break
    if bib_xml and not bib_done:
        heading = options.get("heading", "References")
        head = (f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="360" w:after="120"/></w:pPr><w:r><w:rPr><w:b/>'
                f'<w:sz w:val="28"/></w:rPr><w:t>{_esc(heading)}</w:t></w:r></w:p>') if heading else ""
        body_end = xml.rfind("<w:sectPr")
        if body_end < 0 or body_end < xml.rfind("</w:p>"):
            body_end = xml.rfind("</w:body>")
        edits.append((body_end, body_end, head + bib_xml))

    for s, e, rep in sorted(edits, key=lambda x: (x[0], x[1]), reverse=True):
        xml = xml[:s] + rep + xml[e:]
    files["word/document.xml"] = xml.encode("utf-8")

    if new_notes:
        if foot_xml is None:
            foot_xml = FOOTNOTES_EMPTY
            rels = files["word/_rels/document.xml.rels"].decode("utf-8")
            if "footnotes.xml" not in rels:
                rels = rels.replace("</Relationships>",
                                    '<Relationship Id="rIdPolyCiteFn" Type="http://schemas.openxmlformats.org/'
                                    'officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>'
                                    "</Relationships>")
                files["word/_rels/document.xml.rels"] = rels.encode("utf-8")
            ct = files["[Content_Types].xml"].decode("utf-8")
            if "/word/footnotes.xml" not in ct:
                ct = ct.replace("</Types>", '<Override PartName="/word/footnotes.xml" ContentType="application/'
                                            'vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/></Types>')
                files["[Content_Types].xml"] = ct.encode("utf-8")
        foot_xml = foot_xml.replace("</w:footnotes>", "".join(new_notes) + "</w:footnotes>")
        files["word/footnotes.xml"] = foot_xml.encode("utf-8")

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for info in zin.infolist():
            z.writestr(info, files[info.filename])
        for name in files:
            if name not in zin.namelist():
                z.writestr(name, files[name])
    return out.getvalue()


def bibliography_docx(entries: List[str], options: Dict[str, Any], title: str = "References") -> bytes:
    """A new Word document that only holds a reference list (Export > Word)."""
    tmpl_doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document xmlns:w="http://schemas.'
                'openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships"><w:body><w:p><w:r><w:t>{Bibliography}</w:t></w:r></w:p>'
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" '
                'w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/'
          'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
          'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/'
          'document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+'
          'xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.'
            'openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.'
            'openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.'
             'openxmlformats.org/package/2006/relationships"></Relationships>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", tmpl_doc)
        z.writestr("word/_rels/document.xml.rels", drels)
    opts = dict(options)
    head = (f'<w:p><w:pPr><w:spacing w:after="240"/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="28"/></w:rPr>'
            f'<w:t>{_esc(title)}</w:t></w:r></w:p>') if title else ""
    out = write(b.getvalue(), [], entries, opts)
    if head:
        zin = zipfile.ZipFile(io.BytesIO(out))
        files = {n: zin.read(n) for n in zin.namelist()}
        x = files["word/document.xml"].decode("utf-8").replace("<w:body>", "<w:body>" + head, 1)
        files["word/document.xml"] = x.encode("utf-8")
        o = io.BytesIO()
        with zipfile.ZipFile(o, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in files.items():
                z.writestr(n, d)
        out = o.getvalue()
    return out
