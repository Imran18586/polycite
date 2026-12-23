"""Summaries of highlights, page notes and notes: Word (.docx, written directly) or PDF (fpdf2, DejaVu fonts, so every
language prints). A summary is a list of sections, one per reference:

    {"ref_html": "Smith, J. (2020). <i>Title</i>. ...",   # the reference in the user's citation style
     "file": "smith2020.pdf",
     "entries": [{"kind": "highlight"|"note", "page": 3, "color": "#FFE066", "text": "...", "comment": "...", "tags": [...]}],
     "notes":   [{"text": "...", "tags": [...]}]}
"""
from __future__ import annotations

import html
import io
import os
import re
import zipfile
from datetime import date
from typing import Any, Dict, List, Tuple

FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "fonts")
COLOR_NAMES = {"#FFE066": "yellow", "#8CE99A": "green", "#74C0FC": "blue", "#FFA8D5": "pink", "#FFC078": "orange"}


def html_runs(h: str) -> List[Tuple[str, bool, bool]]:
    """Formatted reference (citeproc HTML) as (text, italic, bold) pieces."""
    out, it, bd = [], 0, 0
    for tok in re.split(r"(<[^>]+>)", h or ""):
        if not tok:
            continue
        if tok.startswith("<"):
            t = tok.lower()
            if re.match(r"<(i|em)\b", t) or ("font-style:italic" in t.replace(" ", "")):
                it += 1
            elif re.match(r"</(i|em)>", t):
                it = max(0, it - 1)
            elif re.match(r"<(b|strong)\b", t):
                bd += 1
            elif re.match(r"</(b|strong)>", t):
                bd = max(0, bd - 1)
            continue
        out.append((html.unescape(tok), it > 0, bd > 0))
    return [(re.sub(r"\s+", " ", t), i, b) for t, i, b in out if t]


def note_text(h: str) -> str:
    """A note (stored as HTML or plain text) as plain text with its line breaks."""
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", h or "")
    t = re.sub(r"(?i)<li[^>]*>", "• ", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _light(hexcol: str, k: float = 0.55) -> Tuple[int, int, int]:
    try:
        c = hexcol.lstrip("#")
        r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except (ValueError, IndexError):
        r, g, b = 255, 224, 102
    return tuple(int(v + (255 - v) * k) for v in (r, g, b))  # type: ignore[return-value]


def _counts(sections) -> str:
    h = sum(1 for s in sections for e in s.get("entries", []) if e.get("kind") != "note")
    n = sum(1 for s in sections for e in s.get("entries", []) if e.get("kind") == "note") + sum(len(s.get("notes", [])) for s in sections)
    return f"{len(sections)} reference(s), {h} highlight(s), {n} note(s)"


def pdf_limits(sections: List[Dict[str, Any]]) -> str:
    """A PDF uses the DejaVu fonts: Chinese, Japanese and Korean are not in them, and Arabic-script text (Urdu, Persian,
    Arabic) is shown with unjoined letters. The Word file shows both correctly."""
    text = " ".join(" ".join([e.get("text", ""), e.get("comment", "")]) for s in sections for e in s.get("entries", [])) + \
        " ".join(n.get("text", "") for s in sections for n in s.get("notes", [])) + " ".join(s.get("ref_html", "") for s in sections)
    cjk = re.search(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]", text)
    arab = re.search(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]", text)
    if cjk or arab:
        which = " and ".join(x for x, y in (("Chinese, Japanese or Korean text", cjk), ("Arabic-script text (Urdu, Arabic, Persian)", arab)) if y)
        return f"The summary contains {which}, which the PDF cannot show correctly. Use the Word format for this summary."
    return ""


# ------------------------------------------------------------------------------------------------ Word
def _x(t: str) -> str:
    return html.escape(t, quote=False).replace("\t", " ")


def _run(t: str, i=False, b=False, size=None, color=None, shade=None) -> str:
    pr = ""
    if b:
        pr += "<w:b/>"
    if i:
        pr += "<w:i/>"
    if color:
        pr += f'<w:color w:val="{color}"/>'
    if size:
        pr += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    if shade:
        pr += f'<w:shd w:val="clear" w:color="auto" w:fill="{shade}"/>'
    parts = t.split("\n")
    body = '<w:br/>'.join(f'<w:t xml:space="preserve">{_x(p)}</w:t>' for p in parts)
    return f"<w:r>{f'<w:rPr>{pr}</w:rPr>' if pr else ''}{body}</w:r>"


def _p(runs: str, style: str = None, ind: int = 0, after: int = None, border: str = None) -> str:
    pr = ""
    if style:
        pr += f'<w:pStyle w:val="{style}"/>'
    if border:
        pr += f'<w:pBdr><w:left w:val="single" w:sz="24" w:space="8" w:color="{border}"/></w:pBdr>'
    if after is not None:
        pr += f'<w:spacing w:after="{after}"/>'
    if ind:
        pr += f'<w:ind w:left="{ind}"/>'
    return f"<w:p>{f'<w:pPr>{pr}</w:pPr>' if pr else ''}{runs}</w:p>"


def to_docx(sections: List[Dict[str, Any]], title: str = "Highlights and notes") -> bytes:
    b = [_p(_run(title), "Title"), _p(_run(f"{_counts(sections)} · {date.today().isoformat()} · PolyCite 1.0.0", size=18, color="666666"), after=240)]
    for s in sections:
        runs = "".join(_run(t, i, bd) for t, i, bd in html_runs(s.get("ref_html", ""))) or _run(s.get("title", "Reference"))
        b.append(_p(runs, "Heading1"))
        if s.get("file"):
            b.append(_p(_run("File: " + s["file"], size=18, color="666666")))
        for e in s.get("entries", []):
            col = (e.get("color") or "#FFE066").lstrip("#").upper()
            head = f"p. {e.get('page', '?')}" + (" · page note" if e.get("kind") == "note" else "")
            if e.get("tags"):
                head += " · " + " ".join("#" + t for t in e["tags"])
            b.append(_p(_run(head, b=True, size=18, color="555555"), after=40, border=col))
            if e.get("kind") != "note" and e.get("text"):
                shade = "%02X%02X%02X" % _light("#" + col)
                b.append(_p(_run(f"“{e['text']}”", i=True, shade=shade), ind=0, after=60 if e.get("comment") else 200, border=col))
            if e.get("comment"):
                b.append(_p(_run(e["comment"]), after=200, border=col))
        notes = [n for n in s.get("notes", []) if note_text(n.get("text", ""))]
        if notes:
            b.append(_p(_run("Notes"), "Heading2"))
            for n in notes:
                if n.get("tags"):
                    b.append(_p(_run(" ".join("#" + t for t in n["tags"]), b=True, size=18, color="555555"), after=40))
                b.append(_p(_run(note_text(n["text"])), after=200))
    body = "".join(b)
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + body +
           '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" w:left="1300" '
           'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/>'
              '<w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
              '<w:pPr><w:spacing w:after="60"/></w:pPr><w:rPr><w:rFonts w:ascii="Cambria" w:hAnsi="Cambria"/><w:b/><w:color w:val="0E3B5C"/><w:sz w:val="40"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
              '<w:pPr><w:keepNext/><w:spacing w:before="360" w:after="80"/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="4" w:color="BBBBBB"/></w:pBdr><w:outlineLvl w:val="0"/></w:pPr>'
              '<w:rPr><w:sz w:val="24"/><w:color w:val="1A1A1A"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
              '<w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:color w:val="0E3B5C"/></w:rPr></w:style>'
              '</w:styles>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '</Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
             '</Relationships>')
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>' + _x(title) + '</dc:title><dc:creator>PolyCite 1.0.0</dc:creator></cp:coreProperties>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/_rels/document.xml.rels", drels)
        z.writestr("docProps/core.xml", core)
    return buf.getvalue()


# ------------------------------------------------------------------------------------------------ PDF
def to_pdf(sections: List[Dict[str, Any]], title: str = "Highlights and notes") -> bytes:
    from fpdf import FPDF

    class Doc(FPDF):
        def footer(self):
            self.set_y(-12)
            self.set_font("DV", "", 8)
            self.set_text_color(130, 130, 130)
            self.cell(0, 6, f"{title} · page {self.page_no()}", align="C")

    pdf = Doc(format="A4")
    pdf.set_margins(20, 18, 20)
    pdf.set_auto_page_break(True, 18)
    for style, f in (("", "DejaVuSans.ttf"), ("B", "DejaVuSans-Bold.ttf"), ("I", "DejaVuSans-Oblique.ttf"), ("BI", "DejaVuSans-BoldOblique.ttf")):
        pdf.add_font("DV", style, os.path.join(FONTS, f))
    pdf.set_title(title)
    pdf.set_creator("PolyCite 1.0.0")
    pdf.add_page()
    W = pdf.w - pdf.l_margin - pdf.r_margin
    pdf.set_font("DV", "B", 18)
    pdf.set_text_color(14, 59, 92)
    pdf.multi_cell(W, 9, title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DV", "", 9)
    pdf.set_text_color(110, 110, 110)
    pdf.multi_cell(W, 5, f"{_counts(sections)} · {date.today().isoformat()} · PolyCite 1.0.0", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    for s in sections:
        if pdf.get_y() > pdf.h - 60:
            pdf.add_page()
        pdf.ln(3)
        pdf.set_text_color(25, 25, 25)
        for t, it, bd in html_runs(s.get("ref_html", "")) or [(s.get("title", "Reference"), False, False)]:
            pdf.set_font("DV", ("B" if bd else "") + ("I" if it else ""), 11)
            pdf.write(6, t)
        pdf.ln(7)
        pdf.set_draw_color(190, 190, 190)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + W, pdf.get_y())
        pdf.ln(2)
        if s.get("file"):
            pdf.set_font("DV", "", 8.5)
            pdf.set_text_color(110, 110, 110)
            pdf.multi_cell(W, 5, "File: " + s["file"], new_x="LMARGIN", new_y="NEXT")
        for e in s.get("entries", []):
            col = e.get("color") or "#FFE066"
            head = f"p. {e.get('page', '?')}" + (" · page note" if e.get("kind") == "note" else "")
            if e.get("tags"):
                head += "   " + " ".join("#" + t for t in e["tags"])
            if pdf.get_y() > pdf.h - 40:
                pdf.add_page()
            y0 = pdf.get_y() + 1
            pdf.set_x(pdf.l_margin + 4)
            pdf.set_font("DV", "B", 8.5)
            pdf.set_text_color(85, 85, 85)
            pdf.multi_cell(W - 4, 5, head, new_x="LMARGIN", new_y="NEXT")
            if e.get("kind") != "note" and e.get("text"):
                pdf.set_x(pdf.l_margin + 4)
                pdf.set_fill_color(*_light(col))
                pdf.set_font("DV", "I", 10)
                pdf.set_text_color(20, 20, 20)
                pdf.multi_cell(W - 4, 5.6, f"“{e['text']}”", fill=True, new_x="LMARGIN", new_y="NEXT")
            if e.get("comment"):
                pdf.set_x(pdf.l_margin + 4)
                pdf.set_font("DV", "", 10)
                pdf.set_text_color(30, 30, 30)
                pdf.multi_cell(W - 4, 5.6, e["comment"], new_x="LMARGIN", new_y="NEXT")
            y1 = pdf.get_y()
            if y1 > y0:  # coloured bar at the left, as in the reader
                try:
                    c = col.lstrip("#")
                    pdf.set_fill_color(int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))
                except (ValueError, IndexError):
                    pdf.set_fill_color(255, 224, 102)
                pdf.rect(pdf.l_margin, y0, 1.6, y1 - y0, style="F")
            pdf.ln(3)
        notes = [n for n in s.get("notes", []) if note_text(n.get("text", ""))]
        if notes:
            pdf.set_font("DV", "B", 10)
            pdf.set_text_color(14, 59, 92)
            pdf.multi_cell(W, 6, "Notes", new_x="LMARGIN", new_y="NEXT")
            for n in notes:
                if n.get("tags"):
                    pdf.set_font("DV", "B", 8.5)
                    pdf.set_text_color(85, 85, 85)
                    pdf.multi_cell(W, 5, " ".join("#" + t for t in n["tags"]), new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("DV", "", 10)
                pdf.set_text_color(30, 30, 30)
                pdf.multi_cell(W, 5.6, note_text(n["text"]), new_x="LMARGIN", new_y="NEXT")
                pdf.ln(2)
    return bytes(pdf.output())
