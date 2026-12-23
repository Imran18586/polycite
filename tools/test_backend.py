import os, sys, json, io, zipfile, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from polycite import formats, docx, dupes
from polycite.store import Library
ris = """TY  - JOUR
AU  - Smith, John A.
AU  - Lee, Mary
TI  - Trust and loyalty in online retail
T2  - Journal of Retailing
PY  - 2020
VL  - 96
IS  - 2
SP  - 145
EP  - 160
DO  - 10.1016/j.jretai.2020.01.003
KW  - trust
KW  - loyalty
ER  - 

TY  - BOOK
AU  - Hair, Joseph F.
AU  - Hult, G. Tomas M.
TI  - A primer on partial least squares structural equation modeling (PLS-SEM)
PY  - 2022
PB  - Sage
CY  - Thousand Oaks, CA
ET  - 3rd
SN  - 9781544396408
ER  - 
"""
it, kind = formats.parse_any(ris, "x.ris"); print(kind, len(it), it[0]["author"], it[0]["page"], it[1]["type"], it[1].get("ISBN"))
bib = r"""@string{jr = "Journal of Retailing"}
@article{smith2020,
  author = {M{\"u}ller, Hans and van der Berg, Anna and {World Health Organization}},
  title = {{Trust} and loyalty: a {SEM} study},
  journal = jr,
  year = 2020, month = mar,
  volume = {96}, number = {2}, pages = {145--160},
  doi = {10.1016/j.jretai.2020.01.003},
  keywords = {trust, loyalty}
}
@incollection{lee2019, author="Lee, M.", title="Chapter one", booktitle="Handbook of X", editor="Doe, J.", publisher="Springer", year="2019", pages="1-20"}
"""
it2, kind = formats.parse_any(bib, "x.bib"); print(kind, it2[0]["author"], it2[0]["container-title"], it2[0]["issued"], it2[0]["page"], it2[0]["_tags"]); print(it2[1]["type"], it2[1]["editor"])
xml = """<?xml version="1.0" encoding="UTF-8"?><xml><records><record><ref-type name="Journal Article">17</ref-type><contributors><authors><author><style face="normal">Iqbal, M. J.</style></author></authors></contributors><titles><title><style>PLS-SEM in practice</style></title><secondary-title>Asian Journal</secondary-title></titles><pages>1-10</pages><volume>3</volume><number>1</number><dates><year>2023</year></dates><electronic-resource-num>10.1234/abc</electronic-resource-num><keywords><keyword>PLS</keyword></keywords></record></records></xml>"""
it3, kind = formats.parse_any(xml, "x.xml"); print(kind, it3)
nb = """PMID- 12345678
TI  - A randomized trial of
      something important.
FAU - Doe, Jane
FAU - Roe, Richard
JT  - The Lancet
TA  - Lancet
DP  - 2021 Mar 5
VI  - 397
IP  - 10277
PG  - 875-87
AID - 10.1016/S0140-6736(21)00001-1 [doi]
"""
it4, kind = formats.parse_any(nb, "x.nbib"); print(kind, it4[0]["title"], it4[0]["page"], it4[0]["DOI"], it4[0]["issued"])
# round trips
for w, rd in ((formats.write_ris, formats.parse_ris), (formats.write_bibtex, formats.parse_bibtex), (formats.write_csljson, formats.parse_csljson)):
    back = rd(w(it + it2))
    ok = [(a.get("title"), a.get("DOI"), formats.year(a)) == (b.get("title"), b.get("DOI"), formats.year(b)) for a, b in zip(it + it2, back)]
    print(w.__name__, len(back), all(ok))
# library
d = tempfile.mkdtemp(); L = Library(d)
ids = [L.add(x, None, x.pop("_tags", [])) for x in (it + it2 + it3)]
c = L.add_collection("Thesis"); L.file_into(ids[:2], c)
print("lib", len(L.all_items()), L.all_items()[0]["_meta"])
print("dupes", dupes.find(L.all_items()))
for s in ["Smith, 2020", "see Smith & Lee, 2020, p. 45", "!Hair et al., 2022", "-Smith, 2020", "Smith, 2020 #3", "#4", "Iqbal, n.d.", "not a citation"]:
    print(repr(s), docx.parse_cite(s))
