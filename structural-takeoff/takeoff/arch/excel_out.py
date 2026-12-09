"""تقرير الحصر المعماري: بند × دور، والملاحظات."""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .schedules import KIND_NAME, KIND_ORDER, Sheet, floors_in, review, summarize

HEAD = PatternFill("solid", fgColor="DDEBF7")


def export(sheets: list[Sheet], path: str, title: str = "الحصر المعماري") -> None:
    s = summarize(sheets)
    floors = floors_in(s)
    wb = Workbook()
    ws = wb.active
    ws.title = "ملخص"
    ws.sheet_view.rightToLeft = True
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["البند", "النوع", "الوحدة"] + floors + ["الإجمالي"])
    for c in ws[2]:
        c.font, c.fill, c.alignment = Font(bold=True), HEAD, Alignment(horizontal="center")
    order = list(dict.fromkeys(KIND_ORDER))
    for kind in order:
        keys = sorted(t for (k, t) in s if k == kind)
        if not keys:
            continue
        name, unit = KIND_NAME[kind]
        tot_f = {f: 0.0 for f in floors}
        for t in keys:
            d = s[(kind, t)]
            ws.append([name, t, unit] + [round(d.get(f, 0), 2) or None for f in floors] + [round(sum(d.values()), 2)])
            for f in floors:
                tot_f[f] += d.get(f, 0)
        if len(keys) > 1:
            ws.append([f"إجمالي {name}", "", unit] + [round(tot_f[f], 2) or None for f in floors]
                      + [round(sum(tot_f.values()), 2)])
            for c in ws[ws.max_row]:
                c.font = Font(bold=True)
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 30
    rv = wb.create_sheet("مراجعة")
    rv.sheet_view.rightToLeft = True
    rv.column_dimensions["A"].width = 130
    rv.append(["ملاحظات المراجعة"])
    rv["A1"].font = Font(bold=True)
    for n in review(sheets) or ["مفيش ملاحظات."]:
        rv.append([n])
    src = wb.create_sheet("الشيتات")
    src.sheet_view.rightToLeft = True
    src.append(["الشيت", "العنوان", "البند", "الدور", "عدد الصفوف", "المجموع", "Grand total"])
    for sh in sheets:
        src.append([sh.name, sh.title, KIND_NAME.get(sh.kind, ("؟",))[0], sh.floor, len(sh.rows),
                    round(sh.total, 2), sh.grand_total])
    wb.save(path)
