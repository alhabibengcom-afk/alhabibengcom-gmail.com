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
    "import_dxf": ("استيراد DXF…", "Import DXF…"),
    "dxf_template": ("قالب DXF…", "DXF template…"),
    "import_office": ("لوحات المكتب (بوست تنشن)…", "Office sheets (PT)…"),
    "office_none": ("ما اتلقاش في اللوحات أي عنصر (S-SLAB-EDGE أو S-TENDON-*).",
                    "No elements found in the sheets (S-SLAB-EDGE or S-TENDON-*)."),
    "office_notes": ("ملاحظات الاستيراد — راجعها:", "Import notes — please review:"),
    "dxf_filter": ("رسمة AutoCAD (*.dxf)", "AutoCAD drawing (*.dxf)"),
    "dxf_title": ("استيراد من رسمة", "Import from drawing"),
    "dxf_units": ("وحدة الرسمة", "Drawing units"),
    "dxf_m_layers": ("1) الـ layers: اربط كل layer بنوع عنصر", "1) Layers: map each layer to an element type"),
    "dxf_layer": ("Layer", "Layer"),
    "dxf_rects": ("مستطيلات", "Rectangles"),
    "dxf_m_text": ("2) الكتابة على الرسمة (C1، F2، B3، S1)", "2) Labels on the drawing (C1, F2, B3, S1)"),
    "dxf_use_text": ("استخدم الكتابة في التعرف", "Use labels for recognition"),
    "dxf_rerun": ("تعرّف تلقائي تاني", "Re-run recognition"),
    "dxf_m_manual": ("3) يدوي: حدد بالماوس على الرسمة", "3) Manual: select on the drawing"),
    "dxf_selected": ("المحدد: {n} مستطيل", "Selected: {n} rectangle(s)"),
    "dxf_assign": ("تعيين للمحدد", "Assign to selection"),
    "dxf_unassign": ("إلغاء التعيين", "Unassign"),
    "dxf_found": ("العناصر اللي اتعرف عليها", "Recognized elements"),
    "dxf_dims": ("الأبعاد", "Size"),
    "dxf_method": ("الطريقة", "Method"),
    "dxf_add": ("ضيف للمشروع", "Add to project"),
    "cancel": ("إلغاء", "Cancel"),
    "dxf_summary": ("الوحدة: {units} | مستطيلات: {total} | اتعرف عليها: {assigned} "
                    "(layer: {layer}، كتابة: {text}، الاتنين: {both}، يدوي: {manual})",
                    "Units: {units} | rectangles: {total} | recognized: {assigned} "
                    "(layer: {layer}, label: {text}, both: {both}, manual: {manual})"),
    "dxf_hint": ("اسحب بالماوس لتحديد أكتر من مستطيل، والعجلة للتكبير، ودبل كليك لعرض الرسمة كلها. "
                 "الأبعاد والعدد من الرسمة؛ التسليح والارتفاعات والأعماق قيم افتراضية لازم تراجعها بعد الإضافة. "
                 "بيتقري بس المستطيلات المقفولة (Polyline)؛ المستطيل المرسوم بـ 4 خطوط منفصلة مش بيتقري. "
                 "ملفات DWG لازم تتحفظ DXF من AutoCAD الأول.",
                 "Drag to select, wheel to zoom, double-click to fit. Size and count come from the drawing; "
                 "reinforcement, heights and depths are defaults to review after adding. Only closed polylines "
                 "are read (rectangles drawn as 4 separate lines are not). Save DWG files as DXF first."),
    "dxf_added": ("اتضاف {n} عنصر من الرسمة — راجع التسليح والارتفاعات", "Added {n} element(s) — review reinforcement and heights"),
    "src_layer": ("layer", "layer"),
    "src_text": ("كتابة", "label"),
    "src_layer+text": ("layer + كتابة", "layer + label"),
    "src_manual": ("يدوي", "manual"),
}

ELEMENT_NAMES = {
    "footing": ("قاعدة منفصلة", "Isolated footing"),
    "column": ("عمود", "Column"),
    "beam": ("كمرة", "Beam"),
    "slab": ("بلاطة مصمتة", "Solid slab"),
    "combined_footing": ("قاعدة مشتركة", "Combined footing"),
    "strip_footing": ("قاعدة شريطية", "Strip footing"),
    "raft": ("لبشة", "Raft"),
    "tie_beam": ("ميدة", "Tie beam"),
    "wall": ("حائط خرساني", "RC wall"),
    "stair": ("قلبة سلم", "Stair flight"),
    "ribbed_slab": ("بلاطة هوردي", "Ribbed (hollow-block) slab"),
    "pt_slab": ("بلاطة بوست تنشن", "Post-tensioned slab"),
}


def tr(key: str, lang: str, **kw) -> str:
    ar, en = TEXTS[key]
    s = ar if lang == "ar" else en
    return s.format(**kw) if kw else s


def element_name(kind: str, lang: str) -> str:
    ar, en = ELEMENT_NAMES[kind]
    return ar if lang == "ar" else en
