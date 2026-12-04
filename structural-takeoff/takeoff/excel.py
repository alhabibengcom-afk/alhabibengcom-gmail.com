"""تصدير نتيجة الحصر لملف Excel (من اليمين للشمال)."""
from __future__ import annotations

from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .elements import ELEMENT_TYPES
from .project import DEFAULT_COVERS, TakeoffResult
from .rebar import segments_text, unit_weight

HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(bold=True, color="FFFFFF")
TOTAL_FONT = Font(bold=True)
WARN_FONT = Font(color="C00000")
THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _sheet(wb: Workbook, title: str, headers: list[str], widths: list[int], first: bool = False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        c = ws.cell(row=1, column=i)
        c.fill, c.font, c.border = HEAD_FILL, HEAD_FONT, BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    return ws


def _row(ws, values: list, fmts: dict[int, str] | None = None, bold: bool = False):
    ws.append(values)
    r = ws.max_row
    for i in range(1, len(values) + 1):
        c = ws.cell(row=r, column=i)
        c.border = BORDER
        if bold:
            c.font = TOTAL_FONT
        if fmts and i in fmts:
            c.number_format = fmts[i]


def export_excel(res: TakeoffResult, path: str) -> None:
    p = res.project
    wb = Workbook()

    # ---------------------------------------------------------------- جدول الكميات
    ws = _sheet(wb, "جدول الكميات", ["م", "البند", "الوحدة", "الكمية الصافية", "الهالك %", "الكمية بالهالك"],
                [6, 44, 10, 16, 10, 16], first=True)
    for i, line in enumerate(res.boq(), 1):
        fmt = {"ton": "0.000", "No.": "0"}.get(line.unit, "0.00")
        _row(ws, [i, line.item, line.unit, line.net, line.waste_pct, line.gross], {4: fmt, 6: fmt})
    ws.append([])
    info = [("المشروع", p.get("name", "")), ("الكود", res.rules.name),
            ("مقاومة الخرسانة (N/mm²)", f"{res.rules.concrete_strength:g} ({'fcu' if res.rules.code == 'ECP' else 'f′c'})"),
            ("fy (N/mm²)", f"{res.rules.fy:g}"), ("طول السيخ التجاري (م)", f"{p.get('stock_length', 12)}"),
            ("تاريخ الحصر", date.today().isoformat())]
    for k, v in info:
        ws.append([None, k, v])

    # ---------------------------------------------------------------- العناصر
    ws = _sheet(wb, "العناصر", ["العنصر", "النوع", "العدد", "خرسانة مسلحة m³", "خرسانة عادية m³", "شدات m²",
                                "حديد kg", "kg / m³"], [16, 16, 8, 16, 16, 12, 12, 10])
    tot = [0.0, 0.0, 0.0, 0.0]
    for e in res.elements:
        rc, pc = e.qty("rc"), e.qty("pc")
        form = e.qty("form") + e.qty("form_pc")
        kg = sum(b.weight for b in e.bars)
        ratio = kg / rc if rc else 0
        _row(ws, [e.name, ELEMENT_TYPES[e.kind], e.count, rc, pc, form, kg, ratio],
             {4: "0.00", 5: "0.00", 6: "0.00", 7: "0.0", 8: "0"})
        for i, v in enumerate((rc, pc, form, kg)):
            tot[i] += v
    _row(ws, ["الإجمالي", "", "", *tot, tot[3] / tot[0] if tot[0] else 0],
         {4: "0.00", 5: "0.00", 6: "0.00", 7: "0.0", 8: "0"}, bold=True)

    # ---------------------------------------------------------------- تفريد الحديد
    ws = _sheet(wb, "تفريد الحديد", ["العنصر", "رقم السيخ", "الوصف", "القطر mm", "الشكل", "أجزاء السيخ (م)",
                                     "عدد/عنصر", "عدد العناصر", "إجمالي العدد", "عدد الوصلات", "طول الوصلة م",
                                     "طول السيخ م", "الطول الكلي م", "kg/m", "الوزن kg"],
                [14, 9, 36, 9, 22, 26, 9, 9, 10, 9, 10, 11, 12, 8, 11])
    for b in res.bars:
        _row(ws, [b.element, b.mark, b.description, b.dia, b.shape, segments_text(b.segments), b.n_per_element,
                  b.n_elements, b.total_bars, b.n_laps, b.lap_m, b.cut_length, b.total_length,
                  unit_weight(b.dia), b.weight],
             {11: "0.00", 12: "0.000", 13: "0.00", 14: "0.000", 15: "0.0"})
    _row(ws, ["الإجمالي", *[""] * 13, res.steel_total], {15: "0.0"}, bold=True)

    # ---------------------------------------------------------------- الحديد حسب القطر
    ws = _sheet(wb, "الحديد حسب القطر", ["القطر mm", "kg/m", "الطول الكلي م", "الوزن kg", "الوزن ton",
                                          "عدد الأسياخ التجارية"], [10, 10, 14, 12, 12, 18])
    stock = float(p.get("stock_length", 12))
    for dia, d in res.steel_by_dia().items():
        _row(ws, [dia, unit_weight(dia), d["length"], d["weight"], d["weight"] / 1000, -(-d["length"] // stock)],
             {2: "0.000", 3: "0.00", 4: "0.0", 5: "0.000", 6: "0"})
    _row(ws, ["الإجمالي", "", "", res.steel_total, res.steel_total / 1000, ""], {4: "0.0", 5: "0.000"}, bold=True)

    # ---------------------------------------------------------------- الفروض والمراجع
    ws = _sheet(wb, "الفروض والمراجع", ["البند", "التفاصيل"], [40, 100])
    assumptions = [
        ("طول السيخ", "مجموع أطوال الأجزاء على محور السيخ، من غير خصم التكسيح (الوزن أحوط بحوالي 1–2%)."),
        ("الوصلات", f"أي سيخ أطول من {stock:g} م بيتقسم ويتضاف له وصلات بطول الوصلة حسب الكود."),
        ("الأعمدة", "الحديد الرأسي = الارتفاع + وصلة الضغط للدور اللي فوق (أو جنش لو آخر دور) + امتداد سفلي لو مدخل."),
        ("الكمرات", "خرسانة الكمرة محسوبة أسفل البلاطة بس لو سمك البلاطة مدخل، عشان ما تتحسبش مرتين."),
        ("الكانات", "عدد الكانات = (الطول ÷ المسافة) + 1، والمحيط حسب البعد الداخلي بعد الغطاء."),
        ("الميد", "شدات الجانبين بس، والخرسانة العادية بعرض الميدة + البروز وبطولها الصافي."),
        ("الحوائط", "الحديد الرأسي = الارتفاع + وصلة شد للي فوق (أو جنش لو آخر دور)، والأفقي بجنش في الطرفين."),
        ("السلالم", "القلبة بس (البلاطة المايلة + الدرج)؛ البسطة بتتحسب بلاطة لوحدها. الحديد الرئيسي ممتد Ld في كل طرف."),
        ("الهوردي", "عدد الأعصاب = البعد ÷ المسافة بين الأعصاب. البلوكات = (المساحة − مسقط الأعصاب) ÷ مساحة البلوك، "
                    "من غير خصم الأجزاء المصمتة حوالين الأعمدة."),
        ("البوست تنشن", "طول الكابل = طول البلاطة + زيادة الشد لكل طرف حي. غير المترابط: مرساة لكل سلك، "
                        "والمترابط: مرساة ودكت لكل كابل. الكراسي = (طول الكابل ÷ المسافة) + 1. الحقن مش محسوب. "
                        "الكابلات بالطول المستقيم من غير زيادة الانحناء (بتفرق أقل من 1%). "
                        "وصلات الحديد العادي حسب كود المشروع؛ قاعدة المكتب إن تصميم البوست تنشن بـ ACI 318-19."),
        ("الغطاء الخرساني (mm)", ", ".join(f"{ELEMENT_TYPES[k]}: {float(v):g}" for k, v in
                                           {**DEFAULT_COVERS, **(p.get("covers") or {})}.items())),
        ("تنبيه", "الحصر للمساعدة والمراجعة، ولازم يراجعه ويعتمده مهندس مسؤول."),
    ]
    for k, v in assumptions:
        _row(ws, [k, v])
    ws.append([])
    _row(ws, ["مراجع الكود المستخدمة", ""], bold=True)
    for ref in res.rules.used.values():
        _row(ws, [ref.code, f"{ref.clause}" + (f" — {ref.note}" if ref.note else "")])
        if not ref.verified:
            ws.cell(row=ws.max_row, column=2).font = WARN_FONT
    unverified = [r for r in res.rules.used.values() if not r.verified]
    if unverified:
        ws.append([])
        _row(ws, ["⚠️ قيم محتاجة مراجعة على نص الكود الأصلي", str(len(unverified))], bold=True)
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True, color="C00000")

    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for c in row:
                if c.alignment.horizontal is None:
                    c.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)
    wb.save(path)
