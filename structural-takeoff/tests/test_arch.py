"""الحصر المعماري من جداول Revit المتصدرة لإكسل."""
from openpyxl import Workbook

from takeoff.arch.__main__ import main
from takeoff.arch.schedules import read_workbook, review, summarize


def _sheet(wb, name, title, hdr, sub, rows, gt):
    ws = wb.create_sheet(name)
    ws.append([title])
    ws.append(hdr)
    ws.append(sub)
    ws.append([])
    for r in rows:
        ws.append(r)
    ws.append(gt)


def _book(path, plaster_1f_copy=True):
    wb = Workbook()
    wb.remove(wb.active)
    walls = ["Type", "Count", "Dimensions", "", "Area", "Volume"]
    dims = ["", "", "Length", "Height", "", ""]
    _sheet(wb, "1.W-102", "حصر حوائط الدور الارضي", walls, dims,
           [["Wall 12cm", "2", "3.00 m", "3.00 m", "18 m²", "2.16 m³"], ["Wall 25cm", "1", "4.00 m", "3.00 m", "12 m²", "3 m³"]],
           ["Grand total: 3", "", "", "", "30 m²", "5.16 m³"])
    _sheet(wb, "2.W-103", "حصر حوائط الدور الاول علوى", walls, dims,
           [["Wall 12cm", "1", "3.00 m", "3.00 m", "9 m²", "1.08 m³"]], ["Grand total: 1", "", "", "", "9 m²", "1.08 m³"])
    pl = [["Plaster Interior", "1", f"{i}.00 m", "3.00 m", f"{3 * i} m²"] for i in range(1, 6)]
    hdr = ["Type", "Count", "Dimensions", "", " Area"]
    sub = ["", "", "Length", "Height", ""]
    _sheet(wb, "3.P-202", "حصر محاره الحوائط الداخليه للارضي", hdr, sub, pl, ["Grand total: 5", "", "", "", "45 m²"])
    _sheet(wb, "4.P-203", "حصر محاره الحوائط الداخليه للدور الاول علوي", hdr, sub,
           pl if plaster_1f_copy else pl[:2], ["Grand total: 5", "", "", "", "45 m²"])
    _sheet(wb, "5.F-800", "حصر الارضيات", ["Type", "Level", "Count", "Area"], ["", "", "", ""],
           [["001-GF", "", "", ""], ["Finish Floor 10cm", "001-GF", "1", "40 m²"], ["001-GF: 1", "", "", "40 m²"],
            ["Finish Floor 10cm", "002-1F", "1", "30 m²"]], ["Grand total: 2", "", "", "70 m²"])
    _sheet(wb, "6.D-1000", "حصر الابواب", ["Level", "Type Mark", "Count", "Dimantions", "", "Area"],
           ["", "", "", "Width", "Height", ""],
           [["001-GF", "D1", "4", "1.00 m", "2.20 m", "8.8 m²"], ["001-GF", "D6", "2", "0.90 m", "<varies>", "4 m²"]],
           ["Grand total: 6", "", "", "", "", "12.8 m²"])
    _sheet(wb, "7.S-900", "حصر الوزر", ["Base Constraint", "Count", "Length"], ["", "", ""],
           [["001-GF", "2", "5.00 m"]], ["Grand total: 2", "", "7.00 m"])
    wb.save(path)


def test_read_and_summarize(tmp_path):
    p = str(tmp_path / "a.xlsx")
    _book(p)
    sheets = read_workbook(p)
    s = summarize(sheets)
    assert s[("walls", "Wall 12cm")] == {"GF": 18.0, "1F": 9.0}
    assert s[("plaster_wall", "Plaster Interior")] == {"GF": 45.0, "1F": 45.0}
    assert s[("floors", "Finish Floor 10cm")] == {"GF": 40.0, "1F": 30.0}
    assert s[("doors", "D1")] == {"GF": 8.8} and s[("doors", "D6")] == {"GF": 4.0}
    assert s[("skirting", "")] == {"GF": 5.0}


def test_review_flags(tmp_path):
    p = str(tmp_path / "a.xlsx")
    _book(p)
    notes = " | ".join(review(read_workbook(p)))
    assert "منسوخ" in notes and "3.P-202" in notes                 # محارة الأول نسخة من الأرضي
    assert "7.S-900" in notes and "Grand total 7.00" in notes      # المجموع 5 مش 7
    assert "<varies>" in notes
    _book(p, plaster_1f_copy=False)
    notes = " | ".join(review(read_workbook(p)))
    assert "منسوخ" not in notes and "4.P-203" in notes             # 6 م² مش 45


def test_cli(tmp_path, capsys):
    p, out = str(tmp_path / "a.xlsx"), str(tmp_path / "boq.xlsx")
    _book(p)
    assert main(["summary", p, "-o", out]) == 0
    assert "محارة حوائط داخلية" in capsys.readouterr().out
    from openpyxl import load_workbook
    assert load_workbook(out).sheetnames == ["ملخص", "مراجعة", "الشيتات"]
