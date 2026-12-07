"""جدول تفريد الحديد (BBS) لملف Excel من اليمين للشمال، بنفس شكل تصدير الحصر."""
from __future__ import annotations

from collections import defaultdict

from openpyxl import Workbook

from ..excel import _row, _sheet
from ..rebar import BarItem, unit_weight


def export_bbs(items: list[BarItem], path: str, title: str, notes: list[str], checks=None, findings=None) -> None:
    wb = Workbook()
    ws = _sheet(wb, "BBS", ["رقم السيخ", "الوصف", "القطر (مم)", "الشكل", "طول القص (مم)", "العدد",
                            "الطول الكلي (م)", "الوزن (كجم)"], [12, 40, 10, 10, 14, 10, 14, 14], first=True)
    by_dia: dict[float, float] = defaultdict(float)
    for it in items:
        _row(ws, [it.mark, it.description, it.dia, it.shape, round(it.cut_length * 1000), it.total_bars,
                  it.total_length, it.weight], {7: "0.00", 8: "0.0"})
        by_dia[it.dia] += it.weight
    ws.append([])
    for dia in sorted(by_dia):
        _row(ws, ["", f"إجمالي T{dia:g}", dia, "", "", "", "", by_dia[dia]], {8: "0.0"}, bold=True)
    _row(ws, ["", "الإجمالي", "", "", "", "", "", sum(by_dia.values())], {8: "0.0"}, bold=True)
    ws.append([])
    for line in [title] + notes:
        ws.append([line])
    if checks:
        c = _sheet(wb, "مراجعة الكود", ["الشرط", "المطلوب", "الموجود", "النتيجة", "المرجع", "ملاحظة"],
                   [28, 16, 16, 26, 70, 30])
        for k in checks:
            _row(c, [k.item, k.required, k.provided, k.status, f"{k.ref.code} — {k.ref.clause}", k.ref.note])
    if findings:
        r = _sheet(wb, "مراجعة الرسمة", ["م", "الملاحظة"], [6, 120])
        for i, f in enumerate(findings, 1):
            _row(r, [i, f])
    s = wb.create_sheet("أوزان الأقطار")
    s.sheet_view.rightToLeft = True
    s.append(["القطر (مم)", "وزن المتر (كجم/م)"])
    for dia in sorted(by_dia):
        s.append([dia, unit_weight(dia)])
    wb.save(path)
