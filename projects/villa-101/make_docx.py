"""مذكرة الحسابات: out/calc_report.md → out/VIL-ST-CALC-R00.docx (pandoc + ضبط الاتجاه من اليمين لليسار)."""
import subprocess
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

OUT = Path(__file__).resolve().parent / "out"
src, dst = OUT / "calc_report.md", OUT / "VIL-ST-CALC-R00.docx"
subprocess.run(["pandoc", str(src), "-f", "gfm", "-o", str(dst), "--metadata", "lang=ar", "--toc", "--toc-depth=2",
                "--metadata", "toc-title=المحتويات"], check=True)

doc = Document(dst)
for sec in doc.sections:
    sec.left_margin = sec.right_margin = Cm(1.8)
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    bidi = OxmlElement("w:bidi")
    sec._sectPr.append(bidi)


def rtl(p):
    pPr = p._p.get_or_add_pPr()
    if pPr.find(qn("w:bidi")) is None:
        pPr.append(OxmlElement("w:bidi"))
    if p.alignment is None:
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for r in p.runs:
        rPr = r._r.get_or_add_rPr()
        if rPr.find(qn("w:rtl")) is None:
            rPr.append(OxmlElement("w:rtl"))
        r.font.name = "Arial"
        rPr.get_or_add_rFonts().set(qn("w:cs"), "Arial")
        r.font.size = r.font.size or Pt(10)


for p in doc.paragraphs:
    rtl(p)
for t in doc.tables:
    tblPr = t._tbl.tblPr
    tblPr.append(OxmlElement("w:bidiVisual"))
    for w in tblPr.findall(qn("w:tblW")):
        tblPr.remove(w)
    tw = OxmlElement("w:tblW")
    tw.set(qn("w:w"), "5000")
    tw.set(qn("w:type"), "pct")
    tblPr.append(tw)
    for gc in t._tbl.findall(qn("w:tblGrid")):
        t._tbl.remove(gc)
    t.style = doc.styles["Table Grid"] if "Table Grid" in [s.name for s in doc.styles] else t.style
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                rtl(p)
                for r in p.runs:
                    r.font.size = Pt(8.5)
for st in ("Normal", "Body Text", "First Paragraph", "Compact"):
    if st in [s.name for s in doc.styles]:
        doc.styles[st].font.name = "Arial"
doc.save(dst)
print(dst)
