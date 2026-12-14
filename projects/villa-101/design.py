"""التصميم الإنشائي الكامل — فيلا قطعة 101 (بدروم + أرضي + 3 أدوار + سطح).

النظام: فلات سلاب (ECP 203-2020)، قواعد منفصلة + سملات، شرائط تحت حوائط القلب، حوائط ساندة للبدروم.
fcu = 25 N/mm²، fy = 400 N/mm² (كانات 240)، جهد التربة 1.5 kg/cm² (من المستخدم — يتأكد من تقرير التربة).

التشغيل:  python3 design.py  → out/ (تقارير Markdown + بيانات JSON يستخدمها drawings.py و boq.py)
الإحداثيات: m، الأصل (0,0) عند تقاطع المحور A مع المحور 1 (معيار المكتب).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "Egyptian codes"))

import warnings  # noqa: E402

warnings.filterwarnings("ignore")

from ecp203 import (design_column, design_flat_slab_floor, design_slab_strip,  # noqa: E402
                    design_stair, design_two_way_slab, design_wall, design_beam)
from ecp203 import params as P  # noqa: E402
from ecp203.report import Report  # noqa: E402
from ecp203.footing import development_length  # noqa: E402

sys.path.insert(0, str(HERE / "lib"))
import mesh as MS  # noqa: E402

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)

# ============================================================== المعطيات
PROJECT = "فيلا قطعة 101"
FCU, FY, FY_ST = 25, 400, 240
Q_ALLOW = 147.1          # kN/m² = 1.5 kg/cm² (صافي — من المستخدم، يتأكد من تقرير التربة)
GAMMA_SOIL = 18.0

# شبكة المحاور (m) — الأصل عند A/1. المحاور الرقمية في اتجاه X، والحرفية في اتجاه Y.
GX = [0.00, 5.70, 10.45, 13.42, 18.37]
GY = [0.00, 5.24, 10.70, 14.10]
AX_X = ["1", "2", "3", "4", "5"]
AX_Y = ["A", "B", "C", "D"]
# حدود الجسم الرئيسي (وش الحوائط الخارجية) بالنسبة لـ A/1
BODY = (-0.20, -0.20, 18.57, 15.17)
CANT_FRONT = 2.245        # بروز البلكونات/البايات الأمامية من المحور A (وش البروز عند y = -2.245)

SLAB_T = 240
COVER = 20

# الأدوار: (الكود، الاسم، المنسوب، SDL، LL، ارتفاع الدور تحته، ارتفاع الدور فوقه)
FLOORS = [
    ("GF", "سقف البدروم / أرضية الدور الأرضي", 1.50, 3.5, 2.0, 3.30, 3.20),
    ("01", "سقف الأرضي / أرضية الدور الأول", 4.70, 3.5, 2.0, 3.20, 3.20),
    ("02", "سقف الأول / أرضية الدور الثاني", 7.90, 3.5, 2.0, 3.20, 3.20),
    ("03", "سقف الثاني / أرضية الدور الثالث", 11.10, 3.5, 2.0, 3.20, 3.20),
    ("RF", "سقف الدور الثالث (السطح)", 14.30, 3.0, 2.0, 3.20, None),
]
RAFT_TOP = -1.80          # منسوب أرضية البدروم (بلاطة على الأرض فوق السملات)
FOUND_LVL = -2.80         # منسوب التأسيس (بطن القواعد) — من المستخدم
GAP = 0.10                # أقل مسافة بين حدود قاعدتين متجاورتين (m)
LOAD_NOTE = ("الأحمال من المعرفة العامة لأن كود الأحمال 201 مش في المرجع: SDL = 1.5 تشطيبات + 2.0 حوائط موزعة "
             "(3.5 kN/m²)، والسطح 3.0 (عزل وبلاط). LL = 2.0 kN/m² للسكني والسطح، و3.0 للبلكونات.")

# فتحة السلم الدائري في سقف الأرضي (+4.70) — من المسقط المعماري
VOID_01 = (7.12, 5.93, 10.44, 14.10)  # الحدود الخارجية للفتحة (للمعلومة)
STAIR_C, STAIR_R, STAIR_Y = (8.80, 11.02), 3.08, 11.64  # مركز ونص قطر الحلقة الخارجية للسلم ومنسوب بدايته
VOID_01_POLY = {"u": [(7.12, 5.93), (10.44, 5.93), (10.44, STAIR_Y), (11.82, STAIR_Y)],
                "arc": {"c": STAIR_C, "r": STAIR_R, "a0": 11.7, "a1": 168.3},
                "back": [(5.78, STAIR_Y), (7.12, STAIR_Y), (7.12, 5.93)]}

# قلب السلم والأسانسير (حوائط خرسانية 20 سم) — x0,y0,x1,y1
CORE = (-0.20, 10.50, 4.30, 15.17)

# الأعمدة: المقاس (عرض في X × طول في Y) mm لكل مجموعة
COL_SIZES = {"corner": (400, 600), "edge": (400, 700), "interior": (500, 800)}
# أعمدة جنب السلم الدائري: أرفع في X علشان متدخلش في الدرج (من المسقط المعماري للأرضي)
COL_SPECIAL = {(1, 2): (300, 1000), (2, 2): (300, 1000)}


def col_size(i, j):
    return COL_SPECIAL.get((i, j), COL_SIZES[loc_of(i, j)])


def loc_of(i, j):
    ex, ey = i in (0, len(GX) - 1), j in (0, len(GY) - 1)
    return "corner" if ex and ey else "edge" if (ex or ey) else "interior"


def col_override():
    out = {}
    for i in range(len(GX)):
        for j in range(len(GY)):
            out[f"{i+1},{j+1}"] = list(col_size(i, j))
    return out


def name_col(i, j):
    return f"C{AX_Y[j]}{AX_X[i]}"


summary = {"project": PROJECT, "grid": {"x": GX, "y": GY, "ax_x": AX_X, "ax_y": AX_Y}, "body": BODY,
           "slab_t": SLAB_T, "fcu": FCU, "fy": FY, "q_allow": Q_ALLOW, "void_01": VOID_01, "void_01_poly": VOID_01_POLY, "core_box": CORE,
           "cant_front": CANT_FRONT, "floors": [], "columns": {}, "notes": [LOAD_NOTE]}
reports: list[Report] = []

# ============================================================== 1) البلاطات (إطار مكافئ)
STRIP_NAME = {"cs": "شريحة العمود", "ms": "شريحة الوسط"}
SEC_NAME = {"L": "ركيزة يسار", "M": "منتصف البحر", "R": "ركيزة يمين"}


def mesh_report(code, title, lvl, r):
    """تقرير نظام التسليح: شبكة كاملة سفلية + علوية في الاتجاهين، وإضافي بين أسياخها حيث As,req > As,mesh."""
    m = Report(title=f"تسليح البلاطة — {title} ({lvl:+.2f}): شبكة كاملة + إضافي")
    t, d_b = SLAB_T, SLAB_T - COVER - MS.MESH["bottom"][1] * 1.5
    rho = P.MIN_RHO_ABS_MILD if P.is_mild(FY) else P.MIN_RHO_ABS_HT
    As_min = m.step("أقل تسليح للبلاطة (لكل متر)", "max(0.6/fy · b·d , ρabs · b·t)",
                    f"max(0.6/{FY}×1000×{d_b:.0f} , {rho}×1000×{t})", max(P.SLAB_MIN_RHO_NUM / FY * 1000 * d_b, rho * 1000 * t),
                    "mm²/m", P.REF_SLAB_MIN)
    for face, lab in (("bottom", "السفلية"), ("top", "العلوية")):
        n, dia = MS.MESH[face]
        a = m.step(f"مساحة الشبكة {lab} {MS.mesh_txt(face)} (كل اتجاه)", "n · π·Ø²/4", f"{n}×π×{dia}²/4",
                   MS.mesh_as(face), "mm²/m")
        m.check(f"الشبكة {lab} ≥ أقل تسليح", a, As_min, "mm²/m", P.REF_SLAB_MIN, "≥")
        m.check(f"مسافة أسياخ الشبكة {lab} ≤ أقصى مسافة", MS.mesh_spacing(face), P.SLAB_MAX_SPACING, "mm",
                P.REF_SLAB_SPACING)
        m.check(f"عدد أسياخ الشبكة {lab} ≥ الحد الأدنى للمتر", n, P.SLAB_MIN_BARS_PER_M, "سيخ/م", P.REF_SLAB_SPACING, "≥")
    for face, dia in (("bottom", MS.MESH["bottom"][1]), ("top", MS.MESH["top"][1])):
        Ld, _ = development_length(FY, FCU, dia)
        m.step(f"طول التماسك لسيخ الشبكة Ø{dia}", "Ld = β(fy/γs)Ø/(4fbu) ≥ حد أدنى", f"Ø{dia}", Ld, "mm", P.REF_LD)
    # جدول كل القطاعات
    rows, worst = [], {}
    for f in r.data["frames"]:
        along = GX if f["direction"] == "x" else GY
        ax = AX_Y[f["line"]] if f["direction"] == "x" else AX_X[f["line"]]
        for sec in f["sections"]:
            face = sec["face"]
            a_, b_ = along[sec["span"]], along[sec["span"] + 1]
            for st in ("cs", "ms"):
                dd = sec.get(st)
                if not dd:
                    continue
                req = float(dd["As_mm2_m"])
                txt, a_add, a_tot = MS.add_bars(req, face)
                rows.append((f"{'X' if f['direction'] == 'x' else 'Y'}-{ax}", f"{sec['span'] + 1}: {b_ - a_:.2f}",
                             SEC_NAME.get(sec["sec"], sec["sec"]), STRIP_NAME[st], "سفلي" if face == "bottom" else "علوي",
                             f"{float(sec['M']):.1f}", f"{req:.0f}", MS.mesh_txt(face), txt or "—", f"{a_tot:.0f}",
                             "✓" if a_tot >= req - 1 else "✗"))
                k = face
                if k not in worst or req > worst[k][0]:
                    worst[k] = (req, a_tot, rows[-1][0] + " بحر " + rows[-1][1] + " " + rows[-1][2] + " " + rows[-1][3])
    for face, (req, tot, where) in worst.items():
        m.check(f"أكبر تسليح {'سفلي' if face == 'bottom' else 'علوي'} مطلوب ({where}): الشبكة + الإضافي ≥ As,req",
                tot, req, "mm²/m", None, "≥")
    m.check("كل القطاعات: الشبكة + الإضافي ≥ المطلوب", sum(1 for x in rows if x[-1] == "✗"), 0, "قطاع")
    n_add = sum(1 for x in rows if x[8] != "—")
    m.results = {"الشبكة السفلية": f"{MS.mesh_txt('bottom')} في الاتجاهين (كل {MS.mesh_spacing('bottom'):.0f} مم)",
                 "الشبكة العلوية": f"{MS.mesh_txt('top')} في الاتجاهين (كل {MS.mesh_spacing('top'):.0f} مم)",
                 "القطاعات المحتاجة إضافي": f"{n_add} من {len(rows)}"}
    m.note("الإضافي بيتحط بين أسياخ الشبكة في نفس الطبقة. الإضافي السفلي: 0.70 L في منتصف البحر. "
           "الإضافي العلوي: 0.33 L من محور العمود على كل ناحية (شريحة العمود) — وشريحة الوسط نفس الطول.")
    m.note("الشبكة السفلية بتتوصل فوق الأعمدة (منطقة ضغط) والعلوية في منتصف البحر (منطقة ضغط)، بطول وصلة ≥ Ld "
           "حسب بند 4-2-5 — وكل الوصلات متبادلة (staggered) مش في قطاع واحد.")
    m.note("أسياخ تكامل الهيكل (structural integrity): سيخين على الأقل من الشبكة السفلية يعدّوا جوه قلب كل عمود في الاتجاهين.")
    m.data["table"] = rows
    return m



floor_results = {}
for code, title, lvl, sdl, ll, hb, ha in FLOORS:
    r = design_flat_slab_floor(GX, GY, h=SLAB_T, SDL=sdl, LL=ll, fcu=FCU, fy=FY, col=(500, 500),
                               col_override=col_override(), H_below=hb, H_above=ha, cover=COVER,
                               title=f"{title} — منسوب {lvl:+.2f} — فلات سلاب {SLAB_T} مم")
    if code == "01":
        r.note("تحليل الإطار المكافئ مبيحسبش فتحة السلم الدائري: البلاطة حوالين الفتحة مسنودة على الكمرات B1–B5 "
               "(مصممة تحت)، ومفيش تسليح جوه منطقة الفتحة. للتأكيد النهائي حلل السقف ده بـ SAFE.")
    floor_results[code] = r
    reports.append(r)
    reports.append(mesh_report(code, title, lvl, r))
    frames = []
    for f in r.data["frames"]:
        frames.append({**f, "sections": [{k: (v if not hasattr(v, "item") else v.item()) for k, v in s.items()}
                                         for s in f["sections"]]})
    summary["floors"].append({"code": code, "title": title, "level": lvl, "SDL": sdl, "LL": ll, "frames": frames,
                              "punching": {f"{i},{j}": {k: (v.item() if hasattr(v, "item") else v) for k, v in d.items()}
                                           for (i, j), d in r.data["punching"].items()},
                              "qu": float(r.data["qu"]), "qD": float(r.data["qD"]), "ok": r.ok})

# ============================================================== 2) البروز الأمامي (كابولي)
SW = P.GAMMA_RC * SLAB_T / 1000
wu_c = P.LOAD_D * (SW + 3.5) + P.LOAD_L * 3.0
P_rail = P.LOAD_D * 2.0  # درابزين/حائط خفيف عند الطرف kN/m
L_c = CANT_FRONT
Mu_c = wu_c * L_c ** 2 / 2 + P_rail * L_c
rc = design_slab_strip(SLAB_T, FCU, FY, Mu_neg=Mu_c, cover=COVER,
                       title=f"البروز الأمامي (كابولي {L_c:.2f} م) — كل الأدوار")
rc.step("الحمل الأقصى على الكابولي", "1.4(SW + 3.5) + 1.6×3.0", f"1.4×({SW:.2f}+3.5) + 4.8", wu_c, "kN/m²", P.REF_LOADS)
rc.step("العزم عند خط الأعمدة A", "wu·L²/2 + Pu,rail·L", f"{wu_c:.2f}×{L_c}²/2 + {P_rail}×{L_c}", Mu_c, "kN·m/m")
rc.check("السمك ≥ L/10 للكابولي", SLAB_T, L_c * 1000 / P.SLAB_T_MIN_ONEWAY["cantilever"], "mm", P.REF_SLAB_T_ONEWAY, "≥")
rc.note("الترخيم لطرف الكابولي لازم يتراجع (ECP 4-3)؛ ولو البروز بيزيد في البلكونة الدائرية الوسطى يتسند على الأعمدة "
        "الدائرية المعمارية (قطر 30 سم) كأعمدة إنشائية.")
reports.append(rc)
summary["cantilever"] = {"L": L_c, "wu": wu_c, "Mu": Mu_c, "top": rc.results.get("top")}
cant_line = wu_c * L_c + P_rail  # kN/m على خط A (قصوى)

# ============================================================== 3) كمرات حول فتحة السلم الدائري (سقف الأرضي)
vx0, vy0, vx1, vy1 = VOID_01
qu01 = floor_results["01"].data["qu"]
beams = []
for name, L, trib, note in (
        ("B1", GY[2] - GY[1], 2.9, "على المحور 2 من B لـ D (بحرين 5.46 + 3.40) — حافة الفتحة اليسرى"),
        ("B2", GY[2] - GY[1], 2.6, "على المحور 3 من B لـ D (بحرين 5.46 + 3.40) — حافة الفتحة اليمنى"),
        ("B3", GX[2] - GX[1], 2.7, "على المحور B بين 2 و 3 — حافة الفتحة السفلية"),
        ("B4", GX[2] - GX[1], 1.8, "على المحور D بين 2 و 3 — فوق السلم الدائري")):
    bw, bh = 300, 600
    w = qu01 * trib + P.LOAD_D * P.GAMMA_RC * bw / 1000 * (bh - SLAB_T) / 1000
    Mu, Qu = w * L ** 2 / 10, 0.6 * w * L
    rb = design_beam(bw, bh, FCU, FY, Mu_pos=Mu, Mu_neg=Mu, Qu=Qu, fy_st=FY_ST,
                     title=f"كمرة {name} {bw // 10}x{bh // 10} — {note}")
    rb.step("الحمل على الكمرة", "qu·عرض التحميل + وزن الجزء الساقط", f"{qu01:.2f}×{trib} + 1.4×25×0.3×0.36", w, "kN/m")
    rb.note("العزوم بمعاملات wL²/10 (كمرة مستمرة مع البلاطة). الكمرة ساقطة 36 سم تحت البلاطة.")
    rb.note("حافة الفتحة المنحنية (فوق السلم الدائري) والحافة الداخلية للـ U: كمرة حافة B5 25x50 — تحتاج تحليل منفصل "
            "(كمرة منحنية بعزوم لي)؛ مقترح مبدئي 4Ø16 سفلي + 3Ø16 علوي + كانات Ø10@150 مقفولة.")
    reports.append(rb)
    beams.append({"name": name, "b": bw, "h": bh, "L": L, "w": w, "results": {k: str(v) for k, v in rb.results.items()},
                  "ok": rb.ok, "note": note})
summary["beams"] = beams

# ============================================================== 4) الأعمدة (تراكم الأحمال من فوق لتحت)
storeys = [  # (اسم الدور اللي العمود فيه، من منسوب، لمنسوب، الأدوار اللي فوقه بتحمّل)
    ("RF-3F", 11.10, 14.30, ["RF"]),
    ("3F-2F", 7.90, 11.10, ["RF", "03"]),
    ("2F-1F", 4.70, 7.90, ["RF", "03", "02"]),
    ("1F-GF", 1.50, 4.70, ["RF", "03", "02", "01"]),
    ("BSMT", RAFT_TOP, 1.50, ["RF", "03", "02", "01", "GF"]),
]
col_reports = []
cols = {}
for i in range(len(GX)):
    for j in range(len(GY)):
        cname = name_col(i, j)
        b, t = col_size(i, j)
        rows = []
        for sname, z0, z1, above in storeys:
            H = z1 - z0
            Pu = 0.0
            Ps = 0.0
            for fc in above:
                fr = floor_results[fc].data
                pu = float(fr["col_loads"][(i, j)]["Pu"])
                if j == 0:  # البروز الأمامي على صف A
                    trib = ((GX[i] - GX[i - 1]) / 2 if i > 0 else 0.2) + ((GX[i + 1] - GX[i]) / 2 if i < len(GX) - 1 else 0.2)
                    pu += cant_line * trib
                qs = fr["qD"] + fr["LL"]
                Pu += pu
                Ps += pu * qs / fr["qu"]
            # وزن العمود نفسه للأدوار من فوق لحد الدور ده
            n_st = len(above)
            sw_col = P.GAMMA_RC * b * t / 1e6 * 3.2 * n_st
            Pu += P.LOAD_D * sw_col
            Ps += sw_col
            top = floor_results[above[-1]].data["col_loads"][(i, j)]
            share = 1.0 if sname == "RF-3F" else 0.5
            Mx, My = float(top["Mx"]) * share, float(top["My"]) * share
            He = 0.9 * (H - SLAB_T / 1000)
            rc_ = design_column(b, t, FCU, FY, Pu=round(Pu, 1), Mx=round(Mx, 1), My=round(My, 1),
                                Hex=round(He * 1000), Hey=round(He * 1000), braced=True,
                                location=loc_of(i, j), title=f"عمود {cname} ({b}x{t}) — {sname}")
            rows.append({"storey": sname, "Pu": round(Pu, 1), "Ps": round(Ps, 1), "Mx": round(Mx, 1), "My": round(My, 1),
                         "ok": rc_.ok, "steel": rc_.results.get("longitudinal"), "ties": rc_.results.get("ties"),
                         "layout": rc_.results.get("layout")})
            if sname == "BSMT" or not rc_.ok:
                col_reports.append(rc_)
        cols[cname] = {"i": i, "j": j, "x": GX[i], "y": GY[j], "b": b, "t": t, "loc": loc_of(i, j), "rows": rows}
summary["columns"] = cols
reports.extend(col_reports)

# ============================================================== 5) قلب السلم والأسانسير
core_len = 2 * ((CORE[2] - CORE[0]) + (CORE[3] - CORE[1])) + 2.0  # + حوائط بير الأسانسير الداخلية
rw = design_wall(200, 3.2, CORE[2] - CORE[0], FCU, FY, Pu=180.0, Mu=8.0, braced=True, end="restrained",
                 title="حوائط قلب السلم والأسانسير (20 سم) — الأدوار")
rw.note("Pu = 180 kN/m تقديري (بلاطات السلم + سقف غرفة الماكينة + الوزن الذاتي لكل الأدوار). القلب هو العنصر الأساسي "
        "لمقاومة الأحمال الجانبية، وتصميمه للزلازل والرياح محتاج موديل (ETABS) بكود 201 — مش متغطي هنا.")
reports.append(rw)
summary["core"] = {"t": 200, "length": core_len, "vertical": rw.results.get("vertical"),
                   "horizontal": rw.results.get("horizontal")}

# ============================================================== 6) السلالم
rs = design_stair(3.0, 160, 300, 160, finishes=1.5, wL=3.0, kind="longitudinal", support="simple",
                  fcu=FCU, fy=FY, title="السلم الرئيسي (قلب السلم) — قلبة بحر أفقي 3.0 م")
reports.append(rs)
rup = design_two_way_slab(4.30, 4.67, 2.0 + P.GAMMA_RC * 0.15, 1.0, cont_a=0, cont_b=0, t=150, fcu=FCU, fy=FY,
                          title="سقف غرفة الماكينة/بئر السلم +17.50 (بلاطة مصمتة 15 سم على حوائط القلب)")
reports.append(rup)
summary["stair"] = {k: str(v) for k, v in rs.results.items()}
summary["upper_roof"] = {k: str(v) for k, v in rup.results.items()}

# ============================================================== 7) الحوائط الساندة للبدروم
Hw = 1.50 - RAFT_TOP           # 3.30 m
h_soil = 0.0 - RAFT_TOP        # 1.80 m تربة محجوزة (منسوب الأرض الطبيعية ±0.00)
K0, qsur = 0.5, 10.0
n = 400
ds = Hw / n


def w_at(s):  # s من أسفل الحائط
    if s > h_soil:
        return 0.0
    return K0 * (qsur + GAMMA_SOIL * (h_soil - s))


ints = [(k + 0.5) * ds for k in range(n)]
R_top = 3 / Hw ** 3 * sum(w_at(s) * s ** 2 * (3 * Hw - s) / 6 * ds for s in ints)
M_base = R_top * Hw - sum(w_at(s) * s * ds for s in ints)           # حالة التثبيت عند السملة
R_top_ss = sum(w_at(s) * s * ds for s in ints) / Hw                   # حالة الارتكاز البسيط
M_span = max(R_top_ss * (Hw - x) - sum(w_at(s) * (s - x) * ds for s in ints if s > x) for x in ints)
fac = 1.6
rwall = design_slab_strip(250, FCU, FY, Mu_pos=fac * M_span, Mu_neg=fac * abs(M_base), cover=30,
                          title="الحائط الساند للبدروم (25 سم) — شريحة رأسية 1 م")
rwall.step("ضغط التربة", "p = K0·(q + γ·d) ، K0 = 0.5 ، γ = 18 kN/m³ ، q = 10 kN/m²", "",
           f"من {K0*qsur:.1f} عند سطح الأرض لـ {w_at(0):.1f} kN/m² عند منسوب الأرضية", "",
           P.Ref("ضغط التربة في حالة السكون — من المعرفة العامة (كود 202 غير موجود)", None, False))
rwall.step("التحليل (غلاف حالتين)", "بحر 3.30 م بين بلاطة الأرضية/السملة (−1.80) وسقف البدروم (+1.50)", "",
           f"M موجب (ارتكاز بسيط) = {M_span:.1f} ، M سالب عند القاعدة (تثبيت في السملة) = {abs(M_base):.1f} kN·m/m (تشغيل)", "")
rwall.note("الحائط بيقعد على السملة المحيطية (TB1)، وبلاطة أرضية البدروم 15 سم بتسنده من تحت.")
rwall.note("مفيش مياه جوفية فوق منسوب التأسيس (افتراض): لو تقرير التربة أثبت مياه، الحائط والأساسات يتعاد تصميمهم "
           "للضغط الهيدروستاتيكي والطفو، مع عزل مياه.")
reports.append(rwall)
summary["retaining_wall"] = {"t": 250, "H": Hw, "Mbase": M_base, "Mspan": M_span,
                             "results": {k: str(v) for k, v in rwall.results.items()}}

# ============================================================== 8) القواعد المنفصلة + الشرائط + السملات
from ecp203 import design_isolated_footing  # noqa: E402

Df = -FOUND_LVL                                   # عمق التأسيس من الأرض الطبيعية
perim = 2 * ((BODY[2] - BODY[0]) + (BODY[3] - BODY[1]))
W_wall_m = P.GAMMA_RC * 0.25 * Hw                 # وزن الحائط الساند لكل متر (تشغيل)
qD_ratio = 0.78                                   # (SW+SDL)/(SW+SDL+LL) ≈ 9.5/11.5
CORE_LINE = 125.0                                 # حمل تشغيل حوائط القلب kN/m (180 قصوى ÷ 1.45)
cx0, cy0, cx1, cy1 = CORE
in_core = {(0, 2), (0, 3)}                        # CC1 و CD1 جوه حائط القلب الشمال
COMBINED = {(1, 2), (1, 3)}                       # CC2 + CD2: مستحيل يفضلوا منفصلين (محشورين بين SF2 وبعض) → مشتركة

# --- شرائط حوائط القلب (مستطيلات: x0,y0,x1,y1) — اليمين لا مركزية لجوه
strips = []
foot_reports = []


def strip_footing(name, length, along_x, line_load, extra=0.0, ecc_inward=False, fixed=None):
    Ptot = line_load * length + extra
    r = design_isolated_footing(200, round(length * 1000), round(Ptot * qD_ratio, 1), round(Ptot * (1 - qD_ratio), 1),
                                Q_ALLOW, fcu=FCU, fy=FY, cover=75, location="interior",
                                title=f"قاعدة شريطية {name} تحت حائط القلب (طول {length:.2f} م)")
    r.note("اتصممت بأداة القواعد كقاعدة تحت 'عمود' 20 سم × طول الحائط. الحمل = حمل الحائط + أي أعمدة جواه.")
    if ecc_inward:
        r.note("القاعدة دي لا مركزية لجوه القلب (وش الحائط الخارجي = حدها) علشان متتداخلش مع قاعدة CC2. "
               "اللامركزية بيشيلها صندوق القلب الجاسئ والسملات — لازم تتراجع في التحليل النهائي.")
    foot_reports.append(r)
    return r


def dims(rep):
    B, L, h = rep.results["B × L × h"].replace(" mm", "").split(" × ")
    return float(B) / 1000, float(L) / 1000, float(h)


# الحائط الشمال (x = cx0 + 0.1) + CC1 + CD1
extra_left = sum(cols[name_col(i, j)]["rows"][-1]["Ps"] for i, j in in_core)
rl = strip_footing("SF1", cy1 - cy0, False, CORE_LINE, extra_left)
Bl, Ll, hl = dims(rl)
xc = cx0 + 0.10
strips.append({"name": "SF1", "x0": xc - Bl / 2, "y0": (cy0 + cy1) / 2 - Ll / 2, "x1": xc + Bl / 2,
               "y1": (cy0 + cy1) / 2 + Ll / 2, "h": hl, "rep": rl.results})
# الحائط اليمين (x = cx1 - 0.1) لا مركزي لجوه
rr_ = strip_footing("SF2", cy1 - cy0, False, CORE_LINE, ecc_inward=True)
Br, Lr, hr = dims(rr_)
strips.append({"name": "SF2", "x0": cx1 - Br, "y0": (cy0 + cy1) / 2 - Lr / 2, "x1": cx1, "y1": (cy0 + cy1) / 2 + Lr / 2,
               "h": hr, "rep": rr_.results})
# بير الأسانسير: قاعدة/حفرة تحت حوائطه (طول 4×1.8 م)
Pe_ = CORE_LINE * 7.2
x_lo = strips[0]["x1"] + GAP          # بعد SF1
x_hi = strips[1]["x0"] - GAP          # قبل SF2
B_e = math.floor((x_hi - x_lo) * 20) / 20
L_e = math.ceil(1.1 * Pe_ / Q_ALLOW / B_e * 20) / 20
re_ = design_isolated_footing(1800, 1800, round(Pe_ * qD_ratio, 1), round(Pe_ * (1 - qD_ratio), 1),
                              Q_ALLOW, fcu=FCU, fy=FY, B=B_e * 1000, Lf=L_e * 1000, h=500, cover=75,
                              title=f"قاعدة بئر الأسانسير SF3 {B_e:.2f}×{L_e:.2f} م (حفرة 1.20 م تحت أرضية البدروم)")
re_.note("العرض محدود بالمسافة بين الشريطتين SF1 وSF2. بطن الحفرة أوطى من باقي القواعد بـ 1.20 م: "
         "الحفر والتربة تحتها لازم تتراجع، وحوائط الحفرة 20 سم بتتصمم كحوائط ساندة صغيرة.")
foot_reports.append(re_)
Be, Le, he = dims(re_)
xe = (x_lo + x_hi) / 2
strips.append({"name": "SF3", "x0": xe - Be / 2, "y0": 13.05 - Le / 2, "x1": xe + Be / 2, "y1": 13.05 + Le / 2,
               "h": he, "rep": re_.results})

# --- القواعد المنفصلة (بأبعاد متعدلة عند التداخل)
fdata = {}
for c in cols.values():
    if (c["i"], c["j"]) in in_core | COMBINED:
        continue
    Ps = c["rows"][-1]["Ps"] + (W_wall_m * ((GX[min(c['i'] + 1, 4)] - GX[max(c['i'] - 1, 0)]) / 2
                                            if c["j"] in (0, 3) else 0)
                                 + W_wall_m * ((GY[min(c['j'] + 1, 3)] - GY[max(c['j'] - 1, 0)]) / 2
                                               if c["i"] in (0, 4) else 0))
    r0 = design_isolated_footing(c["b"], c["t"], round(Ps * qD_ratio, 1), round(Ps * (1 - qD_ratio), 1), Q_ALLOW,
                                 fcu=FCU, fy=FY, cover=75, location="interior")
    B, L, _ = dims(r0)
    fdata[name_col(c["i"], c["j"])] = {"x": c["x"], "y": c["y"], "b": c["b"], "t": c["t"], "Ps": Ps, "B": B, "L": L,
                                       "A": B * L}


def rect(f):
    return (f["x"] - f["B"] / 2, f["y"] - f["L"] / 2, f["x"] + f["B"] / 2, f["y"] + f["L"] / 2)


def overlap(r1, r2, g=GAP):
    return not (r1[2] + g <= r2[0] or r2[2] + g <= r1[0] or r1[3] + g <= r2[1] or r2[3] + g <= r1[1])


def rnd(v):
    return math.ceil(v * 20 - 1e-9) / 20


# --- القاعدة المشتركة CF1 (CC2 + CD2) على المحور 2 — العرض محدود بـ SF2 (x ≤ 4.30) من الشمال
from ecp203 import design_combined_footing  # noqa: E402
c1_, c2_ = cols[name_col(1, 2)], cols[name_col(1, 3)]
P1, P2 = c1_["rows"][-1]["Ps"], c2_["rows"][-1]["Ps"] + W_wall_m * (GX[2] - GX[0]) / 2
B_cf = math.floor(2 * (GX[1] - CORE[2] - GAP) * 20) / 20
xr_ = P2 * (GY[3] - GY[2]) / (P1 + P2)
L_need = 1.1 * (P1 + P2) / (Q_ALLOW * B_cf)
x1_cf = rnd_ = math.ceil((L_need / 2 - xr_) * 20) / 20
rcf = design_combined_footing({"a": c1_["b"], "b": c1_["t"], "D": round(P1 * qD_ratio, 1), "L": round(P1 * (1 - qD_ratio), 1)},
                              {"a": c2_["b"], "b": c2_["t"], "D": round(P2 * qD_ratio, 1), "L": round(P2 * (1 - qD_ratio), 1)},
                              spacing=GY[3] - GY[2], q_allow=Q_ALLOW, fcu=FCU, fy=FY, x1=x1_cf, B=B_cf,
                              title="قاعدة مشتركة CF1 للعمودين CC2 + CD2 (على المحور 2)")
rcf.note("القاعدتين المنفصلتين كانوا هيركبوا على بعض (مساحة كل واحدة كبيرة، والعرض محدود بشريطة القلب SF2)، "
         "فاتعملت قاعدة مشتركة للزوج ده بس. باقي القواعد منفصلة.")
foot_reports.append(rcf)
Bcf, Lcf_mm, hcf = [float(v) for v in rcf.results["B × L × h"].replace(" mm", "").split(" × ")]
Lcf = Lcf_mm / 1000
y_bot = GY[2] - x1_cf
strips.append({"name": "CF1", "x0": GX[1] - Bcf / 2000, "y0": y_bot, "x1": GX[1] + Bcf / 2000, "y1": y_bot + Lcf,
               "h": hcf, "rep": rcf.results})

for _ in range(30):
    changed = False
    names = list(fdata)
    obstacles = [("S", (s_["x0"], s_["y0"], s_["x1"], s_["y1"])) for s_ in strips]
    for a_ in names:
        fa = fdata[a_]
        others = [(n_, rect(fdata[n_])) for n_ in names if n_ != a_] + obstacles
        for n_, rb in others:
            ra = rect(fa)
            if not overlap(ra, rb):
                continue
            ox = min(ra[2], rb[2]) - max(ra[0], rb[0])
            oy = min(ra[3], rb[3]) - max(ra[1], rb[1])
            if ox <= oy:   # اقطع في X: نص العرض ≤ المسافة للعائق
                lim = (rb[0] - fa["x"] - GAP) if rb[0] > fa["x"] else (fa["x"] - rb[2] - GAP)
                if n_ != "S":
                    lim = min(lim, abs(fdata[n_]["x"] - fa["x"]) / 2 - GAP / 2)
                newB = math.floor(2 * lim * 20) / 20
                if newB < fa["B"] and newB > 0.6:
                    fa["B"] = newB
                    fa["L"] = rnd(fa["A"] / newB)
                    changed = True
            else:
                lim = (rb[1] - fa["y"] - GAP) if rb[1] > fa["y"] else (fa["y"] - rb[3] - GAP)
                if n_ != "S":
                    lim = min(lim, abs(fdata[n_]["y"] - fa["y"]) / 2 - GAP / 2)
                newL = math.floor(2 * lim * 20) / 20
                if newL < fa["L"] and newL > 0.6:
                    fa["L"] = newL
                    fa["B"] = rnd(fa["A"] / newL)
                    changed = True
    if not changed:
        break

footings = {}
for n_, f in fdata.items():
    r = design_isolated_footing(f["b"], f["t"], round(f["Ps"] * qD_ratio, 1), round(f["Ps"] * (1 - qD_ratio), 1), Q_ALLOW,
                                fcu=FCU, fy=FY, B=f["B"] * 1000, Lf=f["L"] * 1000, cover=75,
                                title=f"قاعدة العمود {n_} — {f['B']:.2f}×{f['L']:.2f} م")
    B, L, h = dims(r)
    clash = [m for m, rb in [(m, rect(fdata[m])) for m in fdata if m != n_] +
             [(s_["name"], (s_["x0"], s_["y0"], s_["x1"], s_["y1"])) for s_ in strips] if overlap(rect(f), rb, 0.0)]
    if clash:
        r.check(f"مفيش تداخل مع القواعد المجاورة ({', '.join(clash)})", 1, 0, "", P.REF_FOUNDATION_SOIL)
    foot_reports.append(r)
    footings[n_] = {"x": f["x"], "y": f["y"], "B": B, "L": L, "h": h, "results": {k: str(v) for k, v in r.results.items()},
                    "ok": r.ok, "clash": clash}

strip_clash = [(a_["name"], b_["name"]) for k_, a_ in enumerate(strips) for b_ in strips[k_ + 1:]
               if overlap((a_["x0"], a_["y0"], a_["x1"], a_["y1"]), (b_["x0"], b_["y0"], b_["x1"], b_["y1"]), 0.0)]
if strip_clash:
    foot_reports[-1].check(f"مفيش تداخل بين الشرائط/القاعدة المشتركة {strip_clash}", 1, 0, "", P.REF_FOUNDATION_SOIL)

# --- تجميع الأنواع (نفس الأبعاد والتسليح = نفس النوع)
types = {}
for n_, f in sorted(footings.items(), key=lambda kv: -kv[1]["B"] * kv[1]["L"]):
    key = (f["B"], f["L"], f["h"], f["results"].get("bars_along_L"), f["results"].get("bars_along_B"))
    types.setdefault(key, []).append(n_)
ftypes = []
for k, (key, members) in enumerate(types.items(), 1):
    ftypes.append({"type": f"F{k}", "B": key[0], "L": key[1], "h": key[2], "bars_L": key[3], "bars_B": key[4],
                   "cols": members})
    for m in members:
        footings[m]["type"] = f"F{k}"

# --- السملات (كلها 30x60)
TB_B, TB_H = 300, 600
Pu_col_max = max(r_["Pu"] for c_ in cols.values() for r_ in c_["rows"] if r_["storey"] == "BSMT")
tb1_w = P.LOAD_D * (W_wall_m + P.GAMMA_RC * TB_B / 1000 * TB_H / 1000)
tb1 = design_beam(TB_B, TB_H, FCU, FY, Mu_pos=tb1_w * 5.7 ** 2 / 10, Mu_neg=tb1_w * 5.7 ** 2 / 10, Qu=0.6 * tb1_w * 5.7,
                  fy_st=FY_ST, title="سملة محيطية TB1 30x60 — تحت الحائط الساند (بحر 5.70 م)")
tb1.note("حمل الحائط الساند + وزن السملة، بمعاملات wL²/10. السملة كمان بتربط القواعد وبتشيل رد فعل الحائط الأفقي.")
tb2_w = P.LOAD_D * P.GAMMA_RC * TB_B / 1000 * TB_H / 1000 + P.LOAD_D * 0.15 * P.GAMMA_RC * 1.0
tb2 = design_beam(TB_B, TB_H, FCU, FY, Mu_pos=tb2_w * 5.7 ** 2 / 10, Mu_neg=tb2_w * 5.7 ** 2 / 10, Qu=0.6 * tb2_w * 5.7,
                  fy_st=FY_ST, title="سملة داخلية TB2 30x60 — ربط القواعد (بحر 5.70 م)")
TB_BARS = (3, 16)  # كل وش (علوي وسفلي) — أقل حاجة للسملات
for tb in (tb1, tb2):
    Nu = tb.step("قوة الربط المحورية (شد/ضغط)", "10% من أكبر حمل عمود متصل", f"0.10×{Pu_col_max:.0f}",
                 0.10 * Pu_col_max, "kN")
    As_N = tb.step("تسليح الشد المحوري المطلوب (كل القطاع)", "Nu/(fy/γs)", f"{Nu:.0f}e3/({FY}/1.15)",
                   Nu * 1e3 / P.fyd(FY), "mm²")
    As_flex = float(str(tb.results.get("positive.As_design_mm2", 0)))
    d = TB_BARS[1]
    n = max(TB_BARS[0], math.ceil(As_flex / (math.pi * d * d / 4)), math.ceil((As_N + As_flex / 2) / 2 / (math.pi * d * d / 4)))
    As_face = n * math.pi * d * d / 4
    tb.data["bars"] = (n, d)
    tb.check("التسليح المختار كل وش ≥ المطلوب للانحناء", As_face, As_flex, "mm²", None, "≥")
    tb.check("مجموع التسليح الطولي ≥ المطلوب للشد المحوري + نص الانحناء", 2 * As_face, As_N + As_flex / 2, "mm²", None, "≥")
    tb.results["التسليح المعتمد للتنفيذ"] = f"{n}Ø{d} علوي + {n}Ø{d} سفلي + 2Ø12 جانبي (كل وش) — كانات {tb.results.get('shear.stirrups')}"
    tb.note("القوة المحورية 10% من حمل العمود هي قيمة الممارسة المعتادة لسملات الربط (مش من نص الكود في المرجع) — تتراجع.")
tb1.note("السملة 30x60 مع حديد جانبي 2Ø12 كل وش لأن العمق 60 سم.")
foot_reports += [tb1, tb2]
reports.extend(foot_reports)

worst = max(float(r.results.get("q_service", 0) or 0) for r in foot_reports if "q_service" in r.results) \
    if any("q_service" in r.results for r in foot_reports) else None
summary["foundation"] = {"level": FOUND_LVL, "q_allow": Q_ALLOW, "footings": footings, "types": ftypes,
                         "strips": [{k: v for k, v in s_.items() if k != "rep"} | {"results": {k: str(v) for k, v in
                                                                                    s_["rep"].items()}} for s_ in strips],
                         "tb1": {k: str(v) for k, v in tb1.results.items()},
                         "tb2": {k: str(v) for k, v in tb2.results.items()},
                         "tb_size": [TB_B, TB_H], "tb1_bars": list(tb1.data["bars"]), "tb2_bars": list(tb2.data["bars"]),
                         "ok": all(r.ok for r in foot_reports)}

# ============================================================== التقرير
summary["mesh"] = {f: {"n": MS.MESH[f][0], "dia": MS.MESH[f][1], "As": MS.mesh_as(f)} for f in MS.MESH}
summary["ok_all"] = all(r.ok for r in reports)
summary["failing"] = [r.title for r in reports if not r.ok]


def _default(o):
    if hasattr(o, "item"):
        return o.item()
    return str(o)


(OUT / "design_data.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=_default), encoding="utf-8")

def md_table(hdr, rows):
    return "\n".join(["| " + " | ".join(hdr) + " |", "|" + "---|" * len(hdr)] +
                     ["| " + " | ".join(str(c) for c in r_) + " |" for r_ in rows])


def report_md(r_):
    md = r_.to_markdown()
    if "table" in r_.data:
        tbl = ("## جدول التسليح لكل قطاع (لكل متر عرض)\n\n"
               "الإطار = اتجاه الأسياخ ومحور الإطار. As,req من تحليل الإطار المكافئ بعد التوزيع على الشرائح.\n\n" +
               md_table(["الإطار", "البحر: الطول m", "القطاع", "الشريحة", "الوش", "M الإطار kN·m", "As,req mm²/m",
                         "الشبكة", "الإضافي", "المنفذ mm²/m", "✓"], r_.data["table"]) + "\n\n")
        md = md.replace("\n---\n_الحسابات", "\n" + tbl + "---\n_الحسابات", 1)
    return md


SHEETS = [("VIL-ST-ZZ-101", "مسقط المحاور والأعمدة"), ("VIL-ST-B1-102", "مسقط الأساسات والسملات"),
          ("VIL-ST-GF-103/104", "سقف البدروم +1.50 — سفلي/علوي"), ("VIL-ST-01-105/106", "سقف الأرضي +4.70 — سفلي/علوي"),
          ("VIL-ST-TYP-107/108", "سقف الأول والثاني +7.90/+11.10 — سفلي/علوي"),
          ("VIL-ST-RF-109/110", "سقف الثالث (السطح) +14.30 — سفلي/علوي"), ("VIL-ST-ZZ-401", "تفاصيل نموذجية"),
          ("VIL-ST-ZZ-501", "جدول الأعمدة وجدول القواعد")]
n_ok = sum(r.ok for r in reports)
head = [f"# مذكرة الحسابات الإنشائية — {PROJECT}", "",
        "**شركة الحبيب للهندسة والمقاولات — القسم الإنشائي** | رقم المذكرة: VIL-ST-CALC | المراجعة: R00 | الغرض: للمراجعة", "",
        "## 1. بيانات المشروع", "",
        md_table(["البند", "القيمة"], [
            ("المشروع", PROJECT), ("الاستخدام", "فيلا سكنية: بدروم + أرضي + 3 أدوار + سطح وغرفة ماكينة"),
            ("الشبكة", f"{len(GX)} محاور X ({', '.join(AX_X)}) × {len(GY)} محاور Y ({', '.join(AX_Y)}) — "
                       f"{GX[-1]:.2f} × {GY[-1]:.2f} م"),
            ("المناسيب", " / ".join(f"{t_} {l_:+.2f}" for _, t_, l_, *_ in FLOORS)),
            ("النظام الإنشائي", f"بلاطات مسطحة (Flat Slab) {SLAB_T} مم على أعمدة، قلب خرساني للسلم والأسانسير، "
                                "قواعد منفصلة مربوطة بسملات 30x60، وحوائط ساندة للبدروم"),
            ("الكود الحاكم", "الكود المصري لتصميم وتنفيذ المنشآت الخرسانية ECP 203-2020 (حالات الحدود القصوى)")]), "",
        "## 2. المواد والغطاء الخرساني", "",
        md_table(["البند", "القيمة"], [
            ("الخرسانة", f"fcu = {FCU} N/mm² (مكعب 28 يوم) — γc = 1.5"),
            ("الحديد الرئيسي", f"fy = {FY} N/mm² عالي المقاومة ذو نتوءات — γs = 1.15"),
            ("الكانات", f"fy = {FY_ST} N/mm² طري"),
            ("الغطاء", f"البلاطات {COVER} مم — الأعمدة 25 مم — الحوائط 30 مم — القواعد والسملات 75 مم"),
            ("التربة", f"جهد صافي مسموح {Q_ALLOW} kN/m² (1.5 kg/cm²) — منسوب التأسيس {FOUND_LVL:+.2f} — "
                       "من المالك، لازم يتأكد بتقرير أبحاث التربة")]), "",
        "## 3. الأحمال", "",
        md_table(["السقف", "المنسوب", "وزن ذاتي kN/m²", "أحمال ميتة إضافية kN/m²", "حي kN/m²", "qu = 1.4D + 1.6L"], [
            (t_, f"{l_:+.2f}", f"{P.GAMMA_RC * SLAB_T / 1000:.2f}", sd, ll,
             f"{float(floor_results[c_].data['qu']):.2f}") for c_, t_, l_, sd, ll, *_ in FLOORS]), "",
        f"- {LOAD_NOTE}", f"- حمل التصميم: U = 1.4 D + 1.6 L ({P.REF_LOADS}).", "",
        "## 4. منهجية التحليل والتصميم", "",
        "- البلاطات: طريقة الإطار المكافئ (الباب 6) في الاتجاهين، بكل ترتيبات الحمل الحي، وتوزيع العزوم على شريحة العمود "
        "وشريحة الوسط. الأعمدة مقيدة جانبياً (القلب الخرساني بيمنع الحركة).",
        "- القص الثاقب حول كل عمود، والأعمدة بأحمال متراكمة من فوق لتحت مع عزوم الإطار.",
        "- القواعد: منفصلة بأبعاد متعدلة لمنع التداخل، وقاعدة مشتركة CF1، وقواعد شريطية تحت حوائط القلب.",
        "- كل معادلة ومعامل في المذكرة مكتوب جنبه البند والصفحة من الكود؛ والقيم اللي ماتراجعتش على نص الكود الأصلي معلّمة ⚠️.", "",
        "## 5. نظام تسليح البلاطات", "",
        md_table(["الطبقة", "التسليح", "المساحة mm²/m", "ملاحظة"], [
            ("الشبكة السفلية", f"{MS.mesh_txt('bottom')} في الاتجاهين (كل {MS.mesh_spacing('bottom'):.0f} مم)",
             f"{MS.mesh_as('bottom'):.0f}", "كاملة على كل البلاطة"),
            ("الشبكة العلوية", f"{MS.mesh_txt('top')} في الاتجاهين (كل {MS.mesh_spacing('top'):.0f} مم)",
             f"{MS.mesh_as('top'):.0f}", "كاملة على كل البلاطة"),
            ("إضافي سفلي", "بين أسياخ الشبكة حيث As,req > الشبكة", "حسب الجدول", "0.70 L في منتصف البحر"),
            ("إضافي علوي", "بين أسياخ الشبكة حيث As,req > الشبكة", "حسب الجدول", "0.33 L من محور العمود كل ناحية"),
            ("الكابولي الأمامي", f"علوي إضافي {MS.add_bars(float(str(rc.results.get('top')).split('(')[1].split(' ')[0]), 'top')[0] or '—'}",
             "", "يمتد 1.5 × طول الكابولي داخل البلاطة")]), "",
        "التفاصيل لكل إطار وقطاع في بنود «تسليح البلاطة» تحت.", "",
        "## 6. اللوحات المرتبطة", "", md_table(["رقم اللوحة", "العنوان"], SHEETS), "",
        f"## 7. ملخص النتائج ({n_ok} من {len(reports)} عنصر آمن)", "",
        md_table(["#", "العنصر", "الحكم"], [(k + 1, r.title, "آمن ✓" if r.ok else "✗ راجع") for k, r in enumerate(reports)]), "",
        "## 8. حدود المذكرة (لازم تتعمل قبل الاعتماد)", "",
        "- التحليل الجانبي للزلازل والرياح (الكود 201 مش في المرجع) — القلب والأعمدة متصممين للأحمال الرأسية بس.",
        "- فحص الترخيم طويل المدى للبلاطات والكابولي.",
        "- السلم الدائري (تحليل حلزوني) والكمرة المنحنية B5.",
        "- تأكيد جهد التربة ومنسوب المياه الجوفية بتقرير أبحاث التربة.", "",
        "## 9. الحسابات التفصيلية", ""]
body = "\n\n".join(report_md(r) for r in reports)
(OUT / "calc_report.md").write_text("\n".join(head) + "\n\n" + body, encoding="utf-8")
print("OK" if summary["ok_all"] else "FAILING:", *summary["failing"], sep="\n - ")
for t_ in ftypes:
    print(t_["type"], t_["B"], "x", t_["L"], "h", t_["h"], t_["cols"])
for s_ in strips:
    print(s_["name"], round(s_["x1"] - s_["x0"], 2), "x", round(s_["y1"] - s_["y0"], 2), "h", s_["h"])
print("clashes:", {n_: f["clash"] for n_, f in footings.items() if f["clash"]}, "strip clashes:", strip_clash)
