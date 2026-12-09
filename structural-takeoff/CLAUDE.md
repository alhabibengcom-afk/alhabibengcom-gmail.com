# برنامج الحصر الإنشائي — تعليمات للعمل في الفولدر ده

- برنامج ديسكتوب بيشتغل من غير نت (Python). الكود ECP 203-2020 أو ACI 318-19، والاختيار لكل مشروع.
- أي معامل من الكود يتكتب في `takeoff/codes.py` بس، ومعاه `Ref` (البند، و `verified`). ممنوع تكتب أرقام كود جوه دوال العناصر.
- الأبعاد بالمتر، والقطر والمسافات والغطاء بالمليمتر. الأوزان بالكيلوجرام والطن.
- كل عنصر جديد يبقى دالة `calc_<type>` في `takeoff/elements.py` ويتسجل في `CALCULATORS` و `ELEMENT_TYPES`، ومعاه اختبار بقيم محسوبة يدوياً.
- بعد أي تعديل شغّل: `python3 -m pytest -q tests`.
- الواجهة في `takeoff/gui/` (PySide6). حقول النماذج متعرفة في `gui/schema.py` (من غير Qt)، والنصوص في `gui/i18n.py`. عنصر جديد = حقوله في `ELEMENT_FIELDS`.
- اختبارات الواجهة: `QT_QPA_PLATFORM=offscreen python3 -m pytest -q tests`.
- قراءة DXF في `takeoff/dxf/` (ezdxf؛ layers قوالب المكتب S-COL/S-FNDN/ST-* متعرفة في `OFFICE_LAYER_ALIASES`): `reader.py` (مستطيلات/كتابة بالمتر)، `recognize.py` (layer + كتابة + يدوي، وتجميع لعناصر)، `template.py`. الشاشة في `gui/dxf_dialog.py`. رسومات الاختبار بتتولد في `tests/dxf_fixtures.py`.
- لوحات المكتب للبوست تنشن (S-SLAB-EDGE, S-TENDON-*, S-STR-BUB ...) في `takeoff/dxf/office.py`؛ الرسومات بالمتر ومن غير $INSUNITS.
- جدول الكمرات (S-DET-TXT) في `office.py` → `_read_beam_schedule`؛ الكمرة اللي فيها `spans` بتتحسب بـ `_beam_bars_office` (قواعد `BEAM_OFFICE`).
- الرسومات التنفيذية في `takeoff/shop/`: `slab.py` (شبكة البلاطة، قص الأسياخ، أرقام الأسياخ)، `draw.py` (DXF بالمتر)، `bbs_excel.py`، والأوامر `python -m takeoff.shop slab ...`.
- لوحة الحديد الإضافي (S-RFT-LBL: عدد فوق السيخ و L= تحته) في `shop/rft_sheet.py`؛ بتطابق إكسل المكتب بالظبط بأوزان الجدول.
- مراجعة تفاصيل التسليح على الكود في `takeoff/checks.py` (القيم والمراجع في `codes.py`: `DETAIL_ECP`/`DETAIL_ACI`). قيم ECP كلها verified=False لحد ما توصل نسخة سليمة من الكود.
- المساعد الذكي `takeoff/assistant.py`: Ollama على سيرفر المكتب الداخلي (TAKEOFF_AI_HOST / TAKEOFF_AI_MODEL)؛ أي عنوان على النت مرفوض، وبيشرح أرقام البرنامج وما بيحسبش.
- شاشات الأدوات في `gui/tools_dialogs.py` (لوحة التسليح، المساعد). المنطق المشترك للوحة في `shop/run.py`.
- التوزيع في `deploy/` (سيرفر Ollama ويندوز/لينكس، إعداد أجهزة المهندسين، بناء exe بـ `takeoff.spec`).
- الحصر المعماري في `takeoff/arch/`: `schedules.py` بيقرا جداول Revit المتصدرة لإكسل (قوالب المكتب: حوائط/محارة/دهان/أرضيات/وزر/أبواب/شبابيك)، ويجمع بند × دور، ويراجع (Grand total، شيت منسوخ لدور تاني، Level غير العنوان). بيقرا كمان جداول الإنشائي (عادية/مسلحة/سلالم/كمرات/أعمدة/بلاطات/حوائط، م³، الكمية من Total Volume) ويراجع الحجم مقابل الأبعاد وأسماء العادية مقابل المسلحة. الأمر `python -m takeoff.arch summary`.
- استيراد IFC في `takeoff/ifc.py` (ifcopenshell؛ IfcExtrudedAreaSolid مستطيل/مضلع، تجميع بالأبعاد). الاختبارات بتبني موديل بـ ifcopenshell.api.
