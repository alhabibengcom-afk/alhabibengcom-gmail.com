# أداة قراءة ملفات DWG (أي إصدار)

تقرأ ملفات DWG من R12 لحد AutoCAD 2025+ وملفات DXF، وتطلع: الإصدار، وحدة الرسم، الطبقات وعدد العناصر في كل طبقة، البلوكات وعددها، النصوص، وحدود الرسم. تقدر تشغلها على ملف واحد أو على مجلد كامل.

## التسطيب (مرة واحدة)
1. Python 3.9 أو أحدث، وبعدين:
   ```bash
   pip install ezdxf openpyxl
   ```
2. محوّل DWG، اختار واحد:
   - **ODA File Converter** (مجاني ويدعم كل الإصدارات، ده الموصى به): https://www.opendesign.com/guestfiles/oda_file_converter
     الأداة بتلاقيه لوحدها في `C:\Program Files\ODA\`. لو متسطب في مكان تاني، حدد مكانه بمتغير البيئة `ODA_CONVERTER`.
   - **LibreDWG** (`dwg2dxf`): مفتوح المصدر، وكويس للملفات لحد إصدار 2018.

## الاستخدام
```bash
# ملف واحد
python dwg_reader.py plan.dwg

# مجلد كامل + تقرير Excel + النصوص
python dwg_reader.py "D:\Project\Drawings" --texts --excel report.xlsx

# الإصدار بس بسرعة (من غير محوّل)
python dwg_reader.py "D:\Project\Drawings" --version-only

# الاحتفاظ بملفات DXF المحوّلة (للحصر أو المراجعة بعد كده)
python dwg_reader.py plan.dwg --keep-dxf dxf_out
```

| الخيار | الوظيفة |
|---|---|
| `--texts` | استخراج كل النصوص (TEXT/MTEXT) مع الطبقة والإحداثيات |
| `--excel FILE` | تقرير Excel فيه الشيتات Summary وLayers وBlocks وTexts |
| `--json FILE` | نفس البيانات بصيغة JSON |
| `--keep-dxf DIR` | حفظ ملفات DXF الناتجة من التحويل |
| `--version-only` | عرض الإصدار من رأس الملف بس، من غير تحويل |

## ملاحظات
- الإصدار بيتعرف من أول 6 بايت في الملف (AC1009 لحد AC1032)، فبيشتغل حتى لو مفيش محوّل متسطب.
- الملفات التالفة بتتقري في وضع recover، والتقرير بيقول عدد المشاكل اللي اتصلحت.
- معامل التحويل لمتر بيطلع من `$INSUNITS`. لو الوحدة "بدون وحدة" اتأكد منها من الرسم قبل أي حصر.
- ملفات DXF الناتجة تنفع مباشرة مع سكريبتات الحصر والتنظيف والمراجعة.
