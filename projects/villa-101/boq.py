"""حصر كميات تقديري (خرسانة + حديد) — فيلا قطعة 101 → out/VIL-ST-BOQ.xlsx

الكميات من نتائج التصميم (out/design_data.json). الحديد محسوب من التسليح المصمم لكل عنصر،
وفيه نسبة للوصلات والكراسي والهالك. العناصر اللي اتقدّرت بمعدل (كجم/م³) معلّمة "تقديري".
"""
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import mesh as MS  # noqa: E402
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
D = json.loads((OUT / "design_data.json").read_text(encoding="utf-8"))
STEEL = 7850e-6  # kg لكل mm²·m
LAP = 1.10       # وصلات وكراسي وهالك

GX, GY = D["grid"]["x"], D["grid"]["y"]
bx0, by0, bx1, by1 = D["body"]
W, Hb = bx1 - bx0, by1 - by0
T = D["slab_t"] / 1000
area_body = W * Hb
area_cant = W * D["cant_front"] * 0.80   # البروز مش بعرض المبنى كله (بايات وبلكونات)


def mm2(txt):
    m = re.search(r"\((?:As = )?([\d.]+) mm²", str(txt))
    return float(m.group(1)) if m else 0.0


def void_area():
    vp = D["void_01_poly"]
    (x0, y0), (x1, _), (_, ys), _ = vp["u"]
    r = vp["arc"]["r"]
    return (x1 - x0) * (ys - y0) + math.pi * r * r / 2 * 0.85


conc, steel = [], []

# -------------------------------------------------------------- الأساسات
F = D["foundation"]


def bars_kg(txt, width, length):
    return mm2(txt) * width * length * STEEL


pc, fc_, fs_ = 0.0, 0.0, 0.0
for f in F["footings"].values():
    B, L, h = f["B"], f["L"], f["h"] / 1000
    pc += (B + 0.2) * (L + 0.2) * 0.10
    fc_ += B * L * h
    r = f["results"]
    fs_ += bars_kg(r.get("bars_along_L"), B, L + 0.6) + bars_kg(r.get("bars_along_B"), L, B + 0.6)
for st in F["strips"]:
    B, L, h = st["x1"] - st["x0"], st["y1"] - st["y0"], st["h"] / 1000
    pc += (B + 0.2) * (L + 0.2) * 0.10
    fc_ += B * L * h
    r = st["results"]
    if st["name"] == "CF1":
        fs_ += (mm2(r.get("long_bottom")) + mm2(r.get("long_top"))) * B * L * STEEL + 2 * mm2(r.get("transverse_col1")) * 1.3 * B * STEEL
    else:
        fs_ += bars_kg(r.get("bars_along_L"), B, L + 0.6) + bars_kg(r.get("bars_along_B"), L, B + 0.6)
conc.append(("خرسانة عادية تحت القواعد 10 سم", "م³", round(pc, 2), "1:2:4 — بروز 10 سم"))
conc.append(("قواعد منفصلة + شريطية + مشتركة", "م³", round(fc_, 2), f"{len(F['footings'])} قاعدة + {len(F['strips'])} شريطة/مشتركة"))
steel.append(("القواعد — تسليح سفلي (وعلوي للمشتركة)", round(fs_ * LAP), "شامل الجنشات تقريباً (+0.6 م لكل سيخ)"))
perim_ = 2 * (W + Hb)
tb2_len = (len(GX) - 2) * (GY[-1] - GY[0]) + (len(GY) - 2) * (GX[-1] - GX[0])
tb2_net = tb2_len * 0.70
v_tb = perim_ * 0.30 * 0.60 + tb2_net * 0.30 * 0.60
conc.append(("سملات 30x60: TB1 محيطية + TB2 داخلية", "م³", round(v_tb, 2), "الداخلية بعد خصم ~30% جوه القواعد"))


def tb_kg(key, length):
    n, d = F[f"{key}_bars"]
    long_ = (2 * n * d * d + 4 * 144) / 162.2 * (length + 1.2)          # + تماسك جوه القواعد
    stir = length / 0.20 * 2 * (0.15 + 0.45 + 0.10) * 0.395           # كانات Ø8@200
    return long_ + stir


steel.append(("السملات 30x60 — طولي + جانبي + كانات", round((tb_kg("tb1", perim_) + tb_kg("tb2", tb2_net)) * LAP),
              f"TB1 {F['tb1_bars'][0]}Ø{F['tb1_bars'][1]} كل وش، TB2 {F['tb2_bars'][0]}Ø{F['tb2_bars'][1]} كل وش، 2Ø12 جانبي، Ø8@200"))
conc.append(("بلاطة أرضية البدروم 15 سم (على الأرض)", "م³", round(W * Hb * 0.15, 2), "fcu 25"))
steel.append(("بلاطة أرضية البدروم — 5Ø10/م اتجاهين وش واحد", round(2 * 393 * W * Hb * STEEL * LAP), ""))

# -------------------------------------------------------------- الحوائط
rw = D["retaining_wall"]
perim = 2 * (W + Hb)
conc.append(("حوائط ساندة 25 سم (البدروم)", "م³", round(perim * 0.25 * rw["H"], 2), ""))
rv = mm2(rw["results"].get("top")) + mm2(rw["results"].get("bottom"))
steel.append(("حوائط ساندة — رأسي (وشين) + أفقي 6Ø10/م كل وش",
              round((rv * rw["H"] * perim + 2 * 471 * perim * rw["H"]) * STEEL * LAP), ""))
core_h = 17.50 - (-2.40)
cx0, cy0, cx1, cy1 = D["core_box"]
core_len = 2 * ((cx1 - cx0) + (cy1 - cy0)) + 4 * 1.8
conc.append(("حوائط قلب السلم والأسانسير 20 سم", "م³", round(core_len * 0.20 * core_h, 2), "من الشرائط لسقف غرفة الماكينة"))
cv = mm2(D["core"]["vertical"]) + mm2(D["core"]["horizontal"])
steel.append(("حوائط القلب — رأسي وأفقي (وشين)", round(cv * core_len * core_h * STEEL * LAP), ""))

# -------------------------------------------------------------- الأعمدة
c_conc, c_steel = 0.0, 0.0
heights = {"BSMT": 3.30 + 0.6, "1F-GF": 3.20, "2F-1F": 3.20, "3F-2F": 3.20, "RF-3F": 3.20}
for c in D["columns"].values():
    b, t = c["b"] / 1000, c["t"] / 1000
    for r in c["rows"]:
        h = heights[r["storey"]]
        c_conc += b * t * h
        c_steel += mm2(r["steel"]) * h * STEEL
        per = 2 * (b + t)
        c_steel += per * (h / 0.15) * 0.395  # كانات Ø8 كل 15 سم في المتوسط
conc.append(("أعمدة (20 عمود × 5 أدوار + رقاب لحد القواعد)", "م³", round(c_conc, 2), ""))
steel.append(("أعمدة — طولي + كانات", round(c_steel * LAP), "الكانات Ø8 بمتوسط 15 سم"))

# -------------------------------------------------------------- البلاطات
s_total_conc = 0.0
for f in D["floors"]:
    area = area_body + area_cant - (void_area() if f["code"] == "01" else 0)
    v = area * T
    s_total_conc += v
    kg = 2 * (MS.mesh_as("bottom") + MS.mesh_as("top")) * area * STEEL  # شبكتين × اتجاهين
    for fr in f["frames"]:
        along = GX if fr["direction"] == "x" else GY
        for s in fr["sections"]:
            L = along[s["span"] + 1] - along[s["span"]]
            ln = 0.70 * L if s["face"] == "bottom" else 0.33 * L
            for strip, w in (("cs", s["cs_width"]), ("ms", s["ms_width"])):
                if s.get(strip):
                    kg += MS.add_bars(s[strip]["As_mm2_m"], s["face"])[1] * w * ln * STEEL
    kg += MS.add_bars(mm2(D["cantilever"]["top"]), "top")[1] * W * 0.8 * (D["cant_front"] * 2.5) * STEEL
    conc.append((f"بلاطة فلات سلاب {D['slab_t']} مم — {f['title']}", "م³", round(v, 2), f"مساحة ≈ {area:.0f} م²"))
    steel.append((f"بلاطة — {f['title']}", round(kg * LAP), f"شبكة سفلية {MS.mesh_txt('bottom')} + علوية {MS.mesh_txt('top')} كاملة + إضافي"))
conc.append(("سقف غرفة الماكينة 15 سم (+17.50)", "م³", round((cx1 - cx0) * (cy1 - cy0) * 0.15, 2), ""))
steel.append(("سقف غرفة الماكينة", round((cx1 - cx0) * (cy1 - cy0) * 0.15 * 90), "تقديري 90 كجم/م³"))

# -------------------------------------------------------------- كمرات وسلالم
beam_v = sum(0.30 * 0.36 * (GY[3] - GY[1] if b["name"] in ("B1", "B2") else GX[2] - GX[1]) for b in D["beams"])
beam_v += 0.25 * 0.26 * math.pi * D["void_01_poly"]["arc"]["r"]
conc.append(("كمرات حول فتحة السلم الدائري (الجزء الساقط) B1–B5", "م³", round(beam_v, 2), "سقف الأرضي فقط"))
steel.append(("كمرات حول الفتحة", round(beam_v * 160), "تقديري 160 كجم/م³ من الجزء الساقط"))
stair_v = 5 * (2 * 3.4 * 1.10 * 0.16 + 2 * 1.3 * 2.2 * 0.16)
conc.append(("السلم الرئيسي (قلبات وبسطات) — 5 أدوار", "م³", round(stair_v, 2), "تقديري من المسقط"))
steel.append(("السلم الرئيسي", round(stair_v * 100), "تقديري 100 كجم/م³"))
conc.append(("السلم الدائري (الأرضي → الأول)", "م³", 4.5, "تقديري — يتحدد بعد التصميم الحلزوني"))
steel.append(("السلم الدائري", round(4.5 * 130), "تقديري 130 كجم/م³"))

# -------------------------------------------------------------- Excel
wb = Workbook()
hdr_fill = PatternFill("solid", fgColor="1F4E78")
thin = Side(style="thin", color="999999")
box = Border(left=thin, right=thin, top=thin, bottom=thin)


def sheet(ws, headers, rows, widths):
    ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r in rows:
        ws.append(list(r))
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        for c in row:
            c.border = box
            if c.row > 1:
                c.alignment = Alignment(vertical="center", wrap_text=True)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w


ws = wb.active
ws.title = "الخرسانة"
sheet(ws, ["البند", "الوحدة", "الكمية", "ملاحظات"], conc, [55, 10, 12, 40])
n = ws.max_row
ws.append(["إجمالي الخرسانة المسلحة", "م³", f"=SUM(C3:C{n})", "بدون الخرسانة العادية"])
ws.cell(ws.max_row, 1).font = Font(bold=True)
ws.cell(ws.max_row, 3).font = Font(bold=True)

ws2 = wb.create_sheet("الحديد")
sheet(ws2, ["البند", "الوزن (كجم)", "ملاحظات"], steel, [55, 14, 45])
m = ws2.max_row
ws2.append(["إجمالي الحديد", f"=SUM(B2:B{m})", "شامل 10% وصلات وكراسي وهالك"])
ws2.append(["إجمالي الحديد (طن)", f"=B{m + 1}/1000", ""])
for r in (m + 1, m + 2):
    ws2.cell(r, 1).font = Font(bold=True)
    ws2.cell(r, 2).font = Font(bold=True)

ws3 = wb.create_sheet("ملخص")
total_c = sum(r[2] for r in conc if not r[0].startswith("خرسانة عادية"))
total_s = sum(r[1] for r in steel)
sheet(ws3, ["البند", "القيمة", "ملاحظات"], [
    ("إجمالي الخرسانة المسلحة (م³)", round(total_c, 1), ""),
    ("إجمالي الحديد (طن)", round(total_s / 1000, 1), ""),
    ("معدل الحديد (كجم/م³ خرسانة)", round(total_s / total_c, 0), "للمقارنة: الفيلات الفلات سلاب عادة 90–130"),
    ("مسطح المباني (م²)", round(5 * (area_body + area_cant), 0), "5 أسقف"),
    ("معدل الخرسانة (م³/م² مباني)", round(total_c / (5 * (area_body + area_cant)), 3), ""),
    ("ملاحظة", "حصر تقديري من مرحلة التصميم", "الحصر النهائي من لوحات التنفيذ وجداول تشكيل الحديد (BBS)"),
    ("حديد البلاطات", "شبكة كاملة علوي وسفلي", f"سفلي {MS.mesh_txt('bottom')} + علوي {MS.mesh_txt('top')} في الاتجاهين + حديد إضافي حسب التصميم"),
], [40, 22, 55])
wb.move_sheet("ملخص", offset=-2)
wb.save(OUT / "VIL-ST-BOQ.xlsx")
print(f"خرسانة مسلحة ≈ {total_c:.1f} م³ — حديد ≈ {total_s / 1000:.1f} طن — معدل {total_s / total_c:.0f} كجم/م³")
