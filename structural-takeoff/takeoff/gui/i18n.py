"""نصوص الواجهة بالعربي والإنجليزي."""
from __future__ import annotations

TEXTS: dict[str, tuple[str, str]] = {
    "app_title": ("حصر الأعمال الإنشائية", "Structural Takeoff"),
    "new": ("جديد", "New"),
    "open": ("فتح…", "Open…"),
    "save": ("حفظ", "Save"),
    "save_as": ("حفظ باسم…", "Save as…"),
    "export": ("تصدير Excel…", "Export Excel…"),
    "language": ("English", "عربي"),
    "settings": ("إعدادات المشروع", "Project settings"),
    "elements": ("العناصر", "Elements"),
    "add": ("إضافة", "Add"),
    "duplicate": ("نسخ", "Duplicate"),
    "delete": ("حذف", "Delete"),
    "element_name": ("اسم العنصر", "Element name"),
    "no_element": ("ضيف عنصر من زرار «إضافة»", "Add an element with the «Add» button"),
    "extra_bars": ("حديد إضافي من ملف المشروع: {n} سطر (بيتحسب، وتعديله من الملف)",
                   "Extra bars from project file: {n} row(s) (included; edit in file)"),
    "boq": ("جدول الكميات", "Bill of quantities"),
    "by_dia": ("الحديد حسب القطر", "Steel by diameter"),
    "by_element": ("العناصر", "Elements"),
    "item": ("البند", "Item"),
    "unit": ("الوحدة", "Unit"),
    "net": ("صافي", "Net"),
    "gross": ("بالهالك", "With waste"),
    "dia": ("القطر mm", "Ø mm"),
    "length": ("الطول م", "Length m"),
    "weight": ("الوزن kg", "Weight kg"),
    "element": ("العنصر", "Element"),
    "type": ("النوع", "Type"),
    "count": ("العدد", "Count"),
    "rc": ("خرسانة مسلحة m³", "RC m³"),
    "formwork": ("شدات m²", "Formwork m²"),
    "steel": ("حديد kg", "Steel kg"),
    "ratio": ("kg/m³", "kg/m³"),
    "total": ("الإجمالي", "Total"),
    "ok": ("الحسابات محدثة — إجمالي الحديد {t:.3f} طن، والخرسانة المسلحة {c:.2f} م³",
           "Up to date — steel {t:.3f} ton, RC {c:.2f} m³"),
    "unverified": (" | ⚠️ {n} قيمة من الكود محتاجة مراجعة (شيت الفروض والمراجع)",
                   " | ⚠️ {n} code value(s) need checking (see Excel notes sheet)"),
    "error": ("خطأ: {e}", "Error: {e}"),
    "saved": ("اتحفظ: {p}", "Saved: {p}"),
    "exported": ("اتصدّر: {p}", "Exported: {p}"),
    "unsaved_title": ("تعديلات مش محفوظة", "Unsaved changes"),
    "unsaved_msg": ("فيه تعديلات مش محفوظة. تحفظها؟", "There are unsaved changes. Save them?"),
    "open_filter": ("مشروع حصر (*.takeoff);;ملف JSON (*.json)", "Takeoff project (*.takeoff);;JSON file (*.json)"),
    "save_filter": ("مشروع حصر (*.takeoff)", "Takeoff project (*.takeoff)"),
    "excel_filter": ("ملف Excel (*.xlsx)", "Excel file (*.xlsx)"),
    "cannot_export": ("صلّح الأخطاء الأول قبل التصدير.", "Fix the errors before exporting."),
    "disclaimer": ("الحصر للمساعدة والمراجعة، ولازم يراجعه ويعتمده مهندس مسؤول.",
                   "For assistance and review only; must be checked by a responsible engineer."),
}

ELEMENT_NAMES = {
    "footing": ("قاعدة منفصلة", "Isolated footing"),
    "column": ("عمود", "Column"),
    "beam": ("كمرة", "Beam"),
    "slab": ("بلاطة مصمتة", "Solid slab"),
}


def tr(key: str, lang: str, **kw) -> str:
    ar, en = TEXTS[key]
    s = ar if lang == "ar" else en
    return s.format(**kw) if kw else s


def element_name(kind: str, lang: str) -> str:
    ar, en = ELEMENT_NAMES[kind]
    return ar if lang == "ar" else en
