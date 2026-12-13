"""التصميم الإنشائي الكامل — فيلا قطعة 101 (بدروم + أرضي + 3 أدوار + سطح).

النظام: فلات سلاب (ECP 203-2020)، لبشة، حوائط ساندة للبدروم، قلب سلم/أسانسير خرساني.
fcu = 25 N/mm²، fy = 400 N/mm² (كانات 240)، جهد التربة 1.0 kg/cm² (من المستخدم — يتأكد من تقرير التربة).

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

from ecp203 import (design_column, design_flat_slab_floor, design_raft, design_slab_strip,  # noqa: E402
                    design_stair, design_two_way_slab, design_wall, design_beam)
from ecp203 import params as P  # noqa: E402
from ecp203.report import Report  # noqa: E402

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)

# ============================================================== المعطيات
PROJECT = "فيلا قطعة 101"
FCU, FY, FY_ST = 25, 400, 240
Q_ALLOW = 98.1           # kN/m² = 1.0 kg/cm² (صافي — من المستخدم)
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
RAFT_TOP = -1.80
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
M_base = R_top * Hw - sum(w_at(s) * s * ds for s in ints)
M_span = max(R_top * (Hw - x) - sum(w_at(s) * (s - x) * ds for s in ints if s > x) for x in ints)
fac = 1.6
rwall = design_slab_strip(250, FCU, FY, Mu_pos=fac * M_span, Mu_neg=fac * abs(M_base), cover=30,
                          title="الحائط الساند للبدروم (25 سم) — شريحة رأسية 1 م")
rwall.step("ضغط التربة", "p = K0·(q + γ·d) ، K0 = 0.5 ، γ = 18 kN/m³ ، q = 10 kN/m²", "",
           f"من {K0*qsur:.1f} عند سطح الأرض لـ {w_at(0):.1f} kN/m² عند منسوب الأرضية", "",
           P.Ref("ضغط التربة في حالة السكون — من المعرفة العامة (كود 202 غير موجود)", None, False))
rwall.step("التحليل", "حائط مثبت في اللبشة ومرتكز على سقف البدروم ، بحر 3.30 م", "",
           f"Rtop = {R_top:.1f} kN/m ، M(قاعدة) = {M_base:.1f} ، M(بحر) = {M_span:.1f} kN·m/m (تشغيل)", "")
rwall.note("مفيش مياه جوفية فوق منسوب اللبشة (افتراض): لو تقرير التربة أثبت مياه، الحائط واللبشة يتعاد تصميمهم "
           "للضغط الهيدروستاتيكي والطفو، مع عزل مياه.")
reports.append(rwall)
summary["retaining_wall"] = {"t": 250, "H": Hw, "Mbase": M_base, "Mspan": M_span,
                             "results": {k: str(v) for k, v in rwall.results.items()}}

# ============================================================== 8) اللبشة
EXT = 0.70  # بروز اللبشة برة وش الحوائط
rx0, ry0 = BODY[0] - EXT, BODY[1] - EXT
Lx, Ly = BODY[2] - BODY[0] + 2 * EXT, BODY[3] - BODY[1] + 2 * EXT
perim = 2 * ((BODY[2] - BODY[0]) + (BODY[3] - BODY[1]))
W_walls = P.GAMMA_RC * 0.25 * Hw * perim
perim_cols = [c for c in cols.values() if c["loc"] != "interior"]
raft_cols = []
for c in cols.values():
    base = c["rows"][-1]
    Ps = base["Ps"] + (W_walls / len(perim_cols) if c["loc"] != "interior" else 0)
    qD_ratio = 0.78  # نسبة الحمل الميت من حمل التشغيل (SW+SDL)/(SW+SDL+LL) ≈ 9.5/11.5
    raft_cols.append({"x": round(c["x"] - rx0, 3), "y": round(c["y"] - ry0, 3), "c1": c["b"], "c2": c["t"],
                      "D": round(Ps * qD_ratio, 1), "L": round(Ps * (1 - qD_ratio), 1)})
# الجهد المسموح الإجمالي = الصافي + وزن التربة المحفورة (بيتحسب بعد ما السمك يتحدد، بتكرار)
t_guess = 600
for _ in range(3):
    Df = -(RAFT_TOP - t_guess / 1000)
    q_gross_allow = Q_ALLOW + GAMMA_SOIL * Df
    rr = design_raft(round(Lx, 2), round(Ly, 2), raft_cols, q_allow=round(q_gross_allow, 1), fcu=FCU, fy=FY, cover=75,
                     title=f"اللبشة {Lx:.2f}×{Ly:.2f} م — منسوب السطح {RAFT_TOP:+.2f}")
    if rr.results["t_mm"] == t_guess:
        break
    t_guess = rr.results["t_mm"]
rr.note(f"q allow في فحص البرنامج = الجهد الصافي {Q_ALLOW} + γ·Df = {q_gross_allow:.1f} kN/m² (جهد إجمالي)، "
        "والفحص بالجهد الصافي تحت.")
rr.note(f"وزن حوائط البدروم ({W_walls:.0f} kN) اتوزع على أعمدة المحيط.")
t_raft = rr.results["t_mm"]
Df = -(RAFT_TOP - t_raft / 1000)
relief = GAMMA_SOIL * Df
gross = rr.results["q_max_service"]
rr.step("الجهد الصافي على التربة", "q_net = q_gross − γ·Df", f"{gross:.1f} − 18×{Df:.2f}", gross - relief, "kN/m²",
        P.Ref("مقارنة بالجهد الصافي المسموح من تقرير التربة", None, False))
rr.check("q_net ≤ q_allow (1.0 kg/cm²)", gross - relief, Q_ALLOW, "kN/m²", P.REF_FOUNDATION_SOIL)
reports.append(rr)
summary["raft"] = {"x0": rx0, "y0": ry0, "Lx": Lx, "Ly": Ly, "t": t_raft, "q_gross": gross, "q_net": gross - relief,
                   "mesh_x": rr.results.get("mesh_x"), "mesh_y": rr.results.get("mesh_y"), "ok": rr.ok}

# ============================================================== التقرير
summary["ok_all"] = all(r.ok for r in reports)
summary["failing"] = [r.title for r in reports if not r.ok]


def _default(o):
    if hasattr(o, "item"):
        return o.item()
    return str(o)


(OUT / "design_data.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=_default), encoding="utf-8")

head = [f"# مذكرة الحسابات الإنشائية — {PROJECT}", "",
        "**الكود:** ECP 203-2020 (كل العناصر). **المواد:** fcu = 25 N/mm²، fy = 400 N/mm²، كانات 240. "
        f"**التربة:** جهد صافي مسموح {Q_ALLOW} kN/m² (1.0 kg/cm² — من المالك، يتأكد من تقرير التربة).", "",
        "## الفروض العامة", "",
        f"- النظام الإنشائي: فلات سلاب {SLAB_T} مم على شبكة أعمدة {len(GX)}×{len(GY)}، ولبشة، وحوائط ساندة 25 سم للبدروم، "
        "وقلب سلم/أسانسير خرساني 20 سم.",
        f"- {LOAD_NOTE}",
        "- التحليل: إطار مكافئ (الباب 6 صفحة 256) في الاتجاهين بكل ترتيبات الحمل الحي، وأعمدة مقيدة (القلب بيمنع الحركة الجانبية).",
        "- **مش متغطي (لازم يتعمل قبل الاعتماد):** التحليل الجانبي للزلازل والرياح (كود 201 مش في المرجع)، الترخيم، "
        "السلم الدائري (تحليل حلزوني)، وتفاصيل التسليح الإنشائية النهائية.", "",
        "## الملخص", ""]
head.append("| العنصر | الحكم |")
head.append("|---|---|")
for r in reports:
    head.append(f"| {r.title} | {'✓' if r.ok else '✗'} |")
head.append("")
body = "\n\n".join(r.to_markdown() for r in reports)
(OUT / "calc_report.md").write_text("\n".join(head) + "\n\n" + body, encoding="utf-8")
print("OK" if summary["ok_all"] else "FAILING:", *summary["failing"], sep="\n - ")
print("raft t =", t_raft, "q_gross", gross, "q_net", round(gross - relief, 1))
