import sys, os, zipfile, re, io
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from polycite import docx
d = open(sys.argv[1], "rb").read()
sc = docx.scan(d)
cits = [{"html": "<sup>%d</sup>" % (i + 1), "note": True} for i, _ in enumerate(sc["placeholders"])]
out = docx.write(d, cits, ["<div class=\"csl-entry\">A. <i>Book</i>.</div>"], {"hanging": True})
z = zipfile.ZipFile(io.BytesIO(out)); x = z.read("word/document.xml").decode()
import xml.dom.minidom as m; m.parseString(x); m.parseString(z.read("word/footnotes.xml"))
for p in re.findall(r"<w:p>.*?</w:p>", x, re.S)[1:4]:
    print(re.sub(r"<w:r><w:rPr><w:rStyle w:val=\"FootnoteReference\"/>.*?<w:footnoteReference w:id=\"(\d+)\"/></w:r>", r"[^\1]", p).replace("</w:t>", "").__class__ and "".join(re.findall(r"<w:t[^>]*>([^<]*)|\[\^(\d+)\]", re.sub(r"<w:r><w:rPr><w:rStyle w:val=\"FootnoteReference\"/>.*?<w:footnoteReference w:id=\"(\d+)\"/></w:r>", r"<w:t>[^\1]</w:t>", p))[i][0] for i in range(len(re.findall(r"<w:t[^>]*>([^<]*)", re.sub(r"<w:r><w:rPr><w:rStyle w:val=\"FootnoteReference\"/>.*?<w:footnoteReference w:id=\"(\d+)\"/></w:r>", r"<w:t>[^\1]</w:t>", p))))))
