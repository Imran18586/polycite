"""Packs the CSL style and locale repositories into polycite/data (run when updating styles)."""
import json, os, re, sys, zipfile
import xml.etree.ElementTree as ET
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = os.path.join(H, "vendor"); OUT = os.path.join(H, "polycite", "data"); os.makedirs(OUT, exist_ok=True)
NS = {"c": "http://purl.org/net/xbiblio/csl"}
idx = []
with zipfile.ZipFile(os.path.join(OUT, "styles.zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for sub in ("", "dependent"):
        d = os.path.join(V, "styles", sub)
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".csl"):
                continue
            p = os.path.join(d, fn); raw = open(p, "rb").read()
            try:
                root = ET.fromstring(raw)
            except ET.ParseError:
                continue
            info = root.find("c:info", NS)
            title = (info.findtext("c:title", "", NS) or "").strip()
            short = (info.findtext("c:title-short", "", NS) or "").strip()
            fmt = next((c.get("citation-format") for c in info.findall("c:category", NS) if c.get("citation-format")), "")
            fields = [c.get("field") for c in info.findall("c:category", NS) if c.get("field")]
            parent = next((l.get("href").rsplit("/", 1)[-1] for l in info.findall("c:link", NS) if l.get("rel") == "independent-parent"), "")
            sid = fn[:-4]
            z.writestr(("dependent/" if sub else "") + fn, raw)
            idx.append([sid, title, short, fmt, ",".join(fields), parent, root.get("default-locale", "")])
with zipfile.ZipFile(os.path.join(OUT, "locales.zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for fn in sorted(os.listdir(os.path.join(V, "locales"))):
        if fn.startswith("locales-") and fn.endswith(".xml"):
            z.write(os.path.join(V, "locales", fn), fn)
    z.write(os.path.join(V, "locales", "locales.json"), "locales.json")
json.dump(idx, open(os.path.join(OUT, "styles_index.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print(len(idx), "styles;", sum(1 for x in idx if not x[5]), "independent")
