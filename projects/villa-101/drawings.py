"""لوحات DXF الإنشائية — فيلا قطعة 101 (من out/design_data.json و out/arch_underlay.json).

معيار المكتب: مليمتر، الأصل عند A/1، طبقات ST-/GN-، خلفية AR-WALL رمادي، خرطوشة AH-TITLE في Layout A1،
ترقيم V101-ST-<الموقع>-<الرقم>، المراجعة R00، غرض الإصدار "للمراجعة" (من غير تاريخ ولا توقيعات).

python3 drawings.py  → out/dxf/*.dxf + out/png/*.png + out/VIL-ST-drawings.pdf
"""
from __future__ import annotations

import json
import logging
import math
import sys
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
from arabic_text import has_ar, visual  # noqa: E402

logging.disable(logging.WARNING)
OUT = HERE / "out"
(OUT / "dxf").mkdir(parents=True, exist_ok=True)
(OUT / "png").mkdir(parents=True, exist_ok=True)
def _find_template():
    """قالب المكتب AH-template.dxf: من AH_TEMPLATE لو متحدد، وإلا من مهارة alhabeeb-cad-standards أياً كان مكانها."""
    import os
    if os.environ.get("AH_TEMPLATE"):
        return Path(os.environ["AH_TEMPLATE"])
    for root in (Path.home() / ".claude" / "skills", Path.home() / ".claude" / "plugins"):
        hit = next(root.glob("**/alhabeeb-cad-standards/assets/AH-template.dxf"), None) if root.exists() else None
        if hit:
            return hit
    sys.exit("AH-template.dxf مش موجود: حدّد مكانه بـ AH_TEMPLATE=/path/to/AH-template.dxf")


TEMPLATE = _find_template()

D = json.loads((OUT / "design_data.json").read_text(encoding="utf-8"))
ARCH = json.loads((OUT / "arch_underlay.json").read_text(encoding="utf-8"))
GX = [v * 1000 for v in D["grid"]["x"]]
GY = [v * 1000 for v in D["grid"]["y"]]
AXX, AXY = D["grid"]["ax_x"], D["grid"]["ax_y"]
BX0, BY0, BX1, BY1 = [v * 1000 for v in D["body"]]
CANT = D["cant_front"] * 1000
T = D["slab_t"]
SC = 50
PROJECT_CODE = "VIL"


def wrap(s, n):
    words, out, cur = str(s).split(" "), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > n and cur:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    return out + ([cur] if cur else [])


def H(paper):  # ارتفاع النص في الموديل
    return paper * SC


class Sheet:
    def __init__(self, no, title, level, scale="1:50"):
        self.no, self.title, self.level, self.scale = no, title, level, scale
        self.doc = ezdxf.readfile(TEMPLATE)
        self.doc.header["$INSUNITS"] = 4
        self.msp = self.doc.modelspace()
        lay = self.doc.layers
        if "AR-WALL" in lay:
            lay.get("AR-WALL").color = 8
        for name, color in (("ST-COL", 1), ("ST-WALL", 1), ("ST-BEAM", 2), ("ST-RFT", 3), ("ST-TEXT", 7)):
            if name not in lay:
                lay.add(name, color=color)

    # ---------------------------------------------------------- رسم أساسي
    def text(self, x, y, s, h=2.5, layer="ST-TEXT", align=TextEntityAlignment.MIDDLE_CENTER, rot=0.0):
        style = "AH-AR" if has_ar(s) else "AH-EN"
        for k, line in enumerate(str(s).split("\n")):
            t = self.msp.add_text(visual(line).replace("Ø", "%%c"), height=H(h), rotation=rot,
                                  dxfattribs={"layer": layer, "style": style})
            dy = -k * H(h) * 1.6
            px = x - math.sin(math.radians(rot)) * dy
            py = y + math.cos(math.radians(rot)) * dy
            t.set_placement((px, py), align=align)

    def rect(self, x0, y0, x1, y1, layer, hatch=False, dashed=False):
        p = self.msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True,
                                    dxfattribs={"layer": layer})
        # dashed: الكمرات على طبقة ST-BEAM ونوع خطها من الطبقة
        if hatch:
            hh = self.msp.add_hatch(dxfattribs={"layer": layer})
            hh.paths.add_polyline_path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], is_closed=True)
        return p

    def line(self, x0, y0, x1, y1, layer, lt=None):
        e = self.msp.add_line((x0, y0), (x1, y1), dxfattribs={"layer": layer})
        # نوع الخط من الطبقة (BYLAYER) حسب معيار المكتب
        return e

    def underlay(self, code):
        for kind, v in ARCH[code]["prims"]:
            a = {"layer": "AR-WALL"}
            if kind == "L":
                self.msp.add_line(v[:2], v[2:4], dxfattribs=a)
            elif kind == "A":
                self.msp.add_arc(v[:2], v[2], v[3], v[4], dxfattribs=a)
            elif kind == "C":
                self.msp.add_circle(v[:2], v[2], dxfattribs=a)
            elif kind == "P" and len(v) >= 4:
                self.msp.add_lwpolyline([(v[k], v[k + 1]) for k in range(0, len(v) - 1, 2)], dxfattribs=a)

    def grid(self, ext=2600, dims=True):
        y_lo, y_hi = min(GY) - ext - CANT, max(GY) + ext
        x_lo, x_hi = min(GX) - ext, max(GX) + ext
        r = H(4.5)
        for x, lab in zip(GX, AXX):
            self.line(x, y_lo, x, y_hi, "GN-GRID", "CENTER")
            for yy in (y_lo - r, y_hi + r):
                self.msp.add_circle((x, yy), r, dxfattribs={"layer": "GN-GRID-TAG"})
                self.text(x, yy, lab, 5, "GN-GRID-TAG")
        for y, lab in zip(GY, AXY):
            self.line(x_lo, y, x_hi, y, "GN-GRID", "CENTER")
            for xx in (x_lo - r, x_hi + r):
                self.msp.add_circle((xx, y), r, dxfattribs={"layer": "GN-GRID-TAG"})
                self.text(xx, y, lab, 5, "GN-GRID-TAG")
        if dims:
            yd = y_hi - H(9)
            for a, b in zip(GX, GX[1:]):
                self.msp.add_linear_dim(base=(a, yd), p1=(a, max(GY)), p2=(b, max(GY)), dimstyle="AH-1-50",
                                        dxfattribs={"layer": "GN-DIM"}).render()
            self.msp.add_linear_dim(base=(GX[0], yd + H(7)), p1=(GX[0], max(GY)), p2=(GX[-1], max(GY)),
                                    dimstyle="AH-1-50", dxfattribs={"layer": "GN-DIM"}).render()
            xd = x_hi - H(9)
            for a, b in zip(GY, GY[1:]):
                self.msp.add_linear_dim(base=(xd, a), p1=(max(GX), a), p2=(max(GX), b), angle=90, dimstyle="AH-1-50",
                                        dxfattribs={"layer": "GN-DIM"}).render()
            self.msp.add_linear_dim(base=(xd + H(7), GY[0]), p1=(max(GX), GY[0]), p2=(max(GX), GY[-1]), angle=90,
                                    dimstyle="AH-1-50", dxfattribs={"layer": "GN-DIM"}).render()

    def columns(self, labels=True, storey_idx=-1):
        for cname, c in D["columns"].items():
            x, y, b, t = c["x"] * 1000, c["y"] * 1000, c["b"], c["t"]
            self.rect(x - b / 2, y - t / 2, x + b / 2, y + t / 2, "ST-COL", hatch=True)
            if labels:
                self.text(x + b / 2 + H(1.5), y + t / 2 + H(2), f"{cname}\n{b // 10}x{t // 10}", 2.5,
                          align=TextEntityAlignment.MIDDLE_LEFT)

    def slab_edge(self, front=True):
        pts = [(BX0, BY0), (BX1, BY0), (BX1, BY1), (BX0, BY1)]
        self.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "ST-SLAB"})
        if front:
            self.msp.add_lwpolyline([(BX0, BY0), (BX0, -CANT), (BX1, -CANT), (BX1, BY0)],
                                    dxfattribs={"layer": "ST-SLAB"})
            self.text((BX0 + BX1) / 2, -CANT + H(4), f"بروز أمامي (بلكونات/بايات) — كابولي {CANT / 1000:.2f} م — "
                      "حدوده النهائية حسب المعماري", 2.5)

    def core(self):
        cx0, cy0, cx1, cy1 = [v * 1000 for v in D["core_box"]]
        t = 200
        self.rect(cx0, cy0, cx1, cy1, "ST-WALL")
        self.rect(cx0 + t, cy0 + t, cx1 - t, cy1 - t, "ST-WALL")
        ex0, ey0, ex1, ey1 = 1550, 12150, 3350, 13950  # بئر الأسانسير (من المعماري)
        self.rect(ex0, ey0, ex1, ey1, "ST-WALL")
        self.rect(ex0 + t, ey0 + t, ex1 - t, ey1 - t, "ST-WALL")
        self.text((ex0 + ex1) / 2, (ey0 + ey1) / 2, "بئر\nأسانسير", 2.5)
        self.text((cx0 + cx1) / 2, cy0 + H(5), "قلب السلم — حوائط خرسانية 20 سم (W1)", 2.5)

    def notes(self, x, y, lines, h=2.5):
        self.paper_notes = ["ملاحظات:"] + list(lines)
        self.paper_h = min(h, 2.2)

    # ---------------------------------------------------------- اللوحة
    def finish(self, center, height):
        lay = self.doc.layouts.get("A1")
        lay.page_setup(size=(841, 594), margins=(0, 0, 0, 0), units="mm")
        vp_w, vp_h = 620, 566
        lay.add_viewport(center=(22 + vp_w / 2, 12 + vp_h / 2), size=(vp_w, vp_h), view_center_point=center,
                         view_height=vp_h * SC)
        ins = next(e for e in lay if e.dxftype() == "INSERT" and e.dxf.name == "AH-TITLE")
        yy = 580.0
        for k, ln in enumerate(getattr(self, "paper_notes", [])):
            for sub in wrap(ln, 70):
                hh = 3.5 if k == 0 else self.paper_h
                t = lay.add_text(visual(sub).replace("Ø", "%%c"), height=hh,
                                 dxfattribs={"layer": "GN-TEXT", "style": "AH-AR" if has_ar(sub) else "AH-EN"})
                t.set_placement((827, yy), align=TextEntityAlignment.TOP_RIGHT)
                yy -= hh * 1.75
        vals = {"PROJECT": "فيلا قطعة 101", "CLIENT": "—", "CONSULTANT": "شركة الحبيب للهندسة والمقاولات",
                "DWG_TITLE": self.title, "LEVEL": self.level, "DWG_NO": self.no, "REV": "R00", "SCALE": self.scale,
                "SHEET_SIZE": "A1", "PURPOSE": "للمراجعة", "ISSUE_DATE": "", "DRAWN": "مسودة آلية",
                "CHECKED": "", "APPROVED": "", "SHEET_NO": ""}
        for a in ins.attribs:
            if a.dxf.tag in vals:
                a.dxf.text = visual(vals[a.dxf.tag])
                if has_ar(vals[a.dxf.tag]):
                    a.dxf.style = "AH-AR"
        path = OUT / "dxf" / f"{self.no}_R00.dxf"
        self.doc.saveas(path)
        return path


GEN_NOTES = [
    "الخرسانة fcu = 25 N/mm² لكل العناصر — الحديد عالي المقاومة 400/600 — الكانات 240/350.",
    "الغطاء الخرساني: البلاطات 20 مم — الأعمدة 25 مم — الحوائط 30 مم — القواعد والسملات 75 مم.",
    "أطوال الرباط والوصلات حسب ECP 203-2020 بند 4-2-5 (جدول طول التماسك في مذكرة الحسابات).",
    "التصميم بالكود المصري ECP 203-2020 — راجع مذكرة الحسابات لكل عنصر وقائمة القيم المطلوب التحقق منها.",
    "جهد التربة 1.5 kg/cm² من المالك — لازم يتأكد من تقرير أبحاث التربة قبل التنفيذ.",
    "التحليل الجانبي (زلازل/رياح) بكود 201 غير منفذ — مطلوب قبل الاعتماد.",
    "لوحة للمراجعة فقط — غير صالحة للتنفيذ.",
]


import mesh as MS  # noqa: E402  (lib/mesh.py — نفس الشبكة اللي في مذكرة الحسابات)


def add_bars(req, face):
    return MS.add_bars(req, face)[0]


def floor_data(code):
    return next(f for f in D["floors"] if f["code"] == code)


def slab_sheet(code, face, no, level_txt, arch_code, void=False):
    f = floor_data(code)
    title = f"تسليح {'سفلي' if face == 'bottom' else 'علوي'} — {f['title']} ({f['level']:+.2f})"
    s = Sheet(no, title, level_txt)
    s.grid()
    s.slab_edge()
    s.core()
    s.columns(labels=False)
    if void:
        vp = D["void_01_poly"]
        arc = vp["arc"]
        cx, cy, r = arc["c"][0] * 1000, arc["c"][1] * 1000, arc["r"] * 1000
        pts = [(x * 1000, y * 1000) for x, y in vp["u"]]
        n = 40
        for k in range(n + 1):
            a = math.radians(arc["a0"] + (arc["a1"] - arc["a0"]) * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        pts += [(x * 1000, y * 1000) for x, y in vp["back"]]
        s.msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "ST-SLAB-OPNG"})
        hh = s.msp.add_hatch(dxfattribs={"layer": "ST-SLAB-OPNG"})
        hh.set_pattern_fill("ANSI31", scale=40)
        hh.paths.add_polyline_path(pts, is_closed=True)
        s.text(cx, cy - H(16), "فتحة السلم الدائري\n+ فراغ الصالة", 3.0)
        for b in D["beams"]:
            nm = b["name"]
            if nm in ("B1", "B2"):
                x = GX[1] if nm == "B1" else GX[2]
                s.rect(x - 150, GY[1], x + 150, GY[3], "ST-BEAM", dashed=True)
                s.text(x - H(3.5), (GY[1] + GY[2]) / 2, f"{nm} 30x60", 2.5, rot=90)
            else:
                y = GY[1] if nm == "B3" else GY[3]
                s.rect(GX[1], y - 150, GX[2], y + 150, "ST-BEAM", dashed=True)
                s.text((GX[1] + GX[2]) / 2, y + (H(3.5) if nm == "B4" else -H(3.5)), f"{nm} 30x60", 2.5)
        s.text(cx, cy + r + H(9), "B5 25x50 كمرة حافة منحنية حول الفتحة", 2.2)
    s.text((BX0 + BX1) / 2, BY1 + H(9), f"شبكة {'سفلية' if face == 'bottom' else 'علوية'} كاملة {MS.mesh_txt(face)} في الاتجاهين"
           " + الإضافي الموضح", 4.0)
    # النصوص لكل إطار
    for fr in f["frames"]:
        dirx = fr["direction"] == "x"
        line = (GY if dirx else GX)[fr["line"]]
        along = GX if dirx else GY
        for sec in fr["sections"]:
            if sec["face"] != face:
                continue
            j = sec["span"]
            a, b = along[j], along[j + 1]
            L = b - a
            cs, ms = sec["cs"], sec["ms"]
            cs_txt = add_bars(cs["As_mm2_m"], face) if cs else None
            ms_txt = add_bars(ms["As_mm2_m"], face) if ms else None
            if face == "bottom":
                pos = (a + b) / 2
                x0b, x1b = a + 0.15 * L, b - 0.15 * L
            else:
                if sec["sec"] == "L":
                    pos, x0b, x1b = a + 0.18 * L, a - 0.0, a + 0.33 * L
                else:
                    pos, x0b, x1b = b - 0.18 * L, b - 0.33 * L, b
            off = H(3.2)
            # شريحة العمود: إضافي فوق الشبكة (خط سيخ + نص) — لو مفيش إضافي مبيترسمش حاجة
            if cs_txt:
                if dirx:
                    s.line(x0b, line + off * 0.4, x1b, line + off * 0.4, "ST-RFT")
                    s.text(pos, line + off, f"CS {cs_txt}", 2.2)
                else:
                    s.line(line - off * 0.4, x0b, line - off * 0.4, x1b, "ST-RFT")
                    s.text(line - off, pos, f"CS {cs_txt}", 2.2, rot=90)
            if ms_txt and fr["line"] < len(GY if dirx else GX) - 1:
                nxt = (GY if dirx else GX)[fr["line"] + 1]
                mid = (line + nxt) / 2
                if dirx:
                    s.line(x0b, mid - off * 0.4, x1b, mid - off * 0.4, "ST-RFT")
                    s.text(pos, mid - off, f"MS {ms_txt}", 2.2)
                else:
                    s.line(mid + off * 0.4, x0b, mid + off * 0.4, x1b, "ST-RFT")
                    s.text(mid + off, pos, f"MS {ms_txt}", 2.2, rot=90)
    # القص الثاقب
    if face == "top":
        for key, p in f["punching"].items():
            i, j = map(int, key.split(","))
            s.text(GX[i] - H(2), GY[j] - H(9), f"qup/qcup={p['ratio']:.2f}", 1.8, layer="ST-TEXT",
                   align=TextEntityAlignment.MIDDLE_RIGHT)
        cant = add_bars(float(D["cantilever"]["top"].split("(")[1].split(" ")[0]), "top")
        s.text((BX0 + BX1) / 2, -CANT / 2, f"علوي إضافي للكابولي {cant or '—'} عمودي على المحور A — يمتد 1.5×طول الكابولي داخل البلاطة",
               2.5)
    legend = [f"البلاطة {T} مم — شبكة سفلية كاملة {MS.mesh_txt('bottom')} + شبكة علوية كاملة {MS.mesh_txt('top')} في الاتجاهين.",
              "الغطاء الخرساني 20 مم — كراسي حديد Ø12 كل 1.0 م لحمل الشبكة العلوية (تفصيلة 3 لوحة VIL-ST-ZZ-401).",
              "المرسوم = حديد إضافي فوق الشبكة (بين أسياخها) في المكان الموضح بس — CS شريحة العمود، MS شريحة الوسط.",
              "لو مفيش إضافي مرسوم في منطقة، الشبكة لوحدها كفاية.",
              ("الإضافي العلوي فوق الأعمدة يمتد 0.33 من البحر من محور العمود على كل ناحية." if face == "top"
               else "الإضافي السفلي يمتد 0.70 من البحر في النص، والشبكة مستمرة وتُوصل بطول الرباط."),
              "أبعاد الأعمدة في لوحة المحاور والأعمدة VIL-ST-ZZ-101."]
    if void:
        legend.append("منطقة الفتحة المهشرة: مفيش بلاطة ولا تسليح — البلاطة حواليها على الكمرات B1–B5 (مذكرة الحسابات).")
    legend += GEN_NOTES
    s.notes(BX1 + H(80), BY1 + H(10), legend, 2.2)
    return s.finish(((BX0 + BX1) / 2, (BY0 + BY1) / 2 - H(18)), 0)


def grid_sheet():
    s = Sheet(f"{PROJECT_CODE}-ST-ZZ-101", "مسقط المحاور والأعمدة", "كل الأدوار")
    s.grid()
    s.slab_edge(front=False)
    s.core()
    s.columns(labels=True)
    rows = ["جدول مقاسات الأعمدة:"]
    for loc, nm in (("corner", "أعمدة الأركان"), ("edge", "أعمدة الأطراف"), ("interior", "أعمدة داخلية")):
        cs = [n for n, c in D["columns"].items() if c["loc"] == loc]
        c0 = D["columns"][cs[0]]
        rows.append(f"{nm}: {c0['b'] // 10}x{c0['t'] // 10} سم ({', '.join(cs)})")
    rows.append("الأعمدة مستمرة بنفس المقاس من القواعد للسطح — التسليح في جدول الأعمدة VIL-ST-ZZ-501.")
    s.notes(BX1 + H(80), BY1 + H(10), rows + GEN_NOTES, 2.2)
    return s.finish(((BX0 + BX1) / 2, (BY0 + BY1) / 2 - H(18)), 0)


def tbtxt(F, k):
    n, d = F[f"{k}_bars"]
    return f"{n}Ø{d} علوي + {n}Ø{d} سفلي + 2Ø12 جانبي، كانات Ø8@200"


def foundation_sheet():
    F = D["foundation"]
    s = Sheet(f"{PROJECT_CODE}-ST-B1-102", "لوحة الأساسات (قواعد منفصلة + سملات) والحوائط الساندة", "البدروم")
    s.grid()
    w = 250
    s.rect(BX0, BY0, BX1, BY1, "ST-WALL")
    s.rect(BX0 + w, BY0 + w, BX1 - w, BY1 - w, "ST-WALL")
    s.core()
    # السملات: محيطية تحت الحائط الساند + داخلية على المحاور
    s.rect(BX0 - 25, BY0 - 25, BX1 + 25, BY1 + 25, "ST-BEAM")
    s.rect(BX0 + 275, BY0 + 275, BX1 - 275, BY1 - 275, "ST-BEAM")
    for x in GX[1:-1]:
        s.rect(x - 150, GY[0], x + 150, GY[-1], "ST-BEAM")
    for y in GY[1:-1]:
        s.rect(GX[0], y - 150, GX[-1], y + 150, "ST-BEAM")
    s.text((GX[0] + GX[1]) / 2, GY[1] + H(4), "TB2 30x60", 2.2)
    s.text((GX[1] + GX[2]) / 2, BY0 - H(5), "TB1 30x60 (تحت الحائط الساند)", 2.2)
    # القواعد
    for n_, f in F["footings"].items():
        x, y, B, L = f["x"] * 1000, f["y"] * 1000, f["B"] * 1000, f["L"] * 1000
        s.rect(x - B / 2, y - L / 2, x + B / 2, y + L / 2, "ST-FNDN")
        s.text(x, y - L / 2 + H(5), f"{f['type']}  {f['B']:.2f}x{f['L']:.2f}", 2.4)
    for st in F["strips"]:
        s.rect(st["x0"] * 1000, st["y0"] * 1000, st["x1"] * 1000, st["y1"] * 1000, "ST-FNDN")
        s.text((st["x0"] + st["x1"]) * 500, st["y0"] * 1000 + H(5),
               f"{st['name']} {st['x1'] - st['x0']:.2f}x{st['y1'] - st['y0']:.2f}", 2.4)
    s.columns(labels=True)
    s.text(2300, 13050 - H(9), "حفرة أسانسير −1.20 م", 2.0)
    notes = [f"منسوب التأسيس (بطن القواعد) {F['level']:+.2f} — جهد التربة الصافي المسموح {F['q_allow']:.1f} kN/m² "
             "(1.5 kg/cm² من المالك — يتأكد من تقرير التربة).",
             "تحت كل القواعد: خرسانة عادية 10 سم بروز 10 سم من كل ناحية.",
             "أبعاد وتسليح كل نوع قاعدة في جدول القواعد (لوحة VIL-ST-ZZ-501).",
             "SF1/SF2: قواعد شريطية تحت حوائط القلب — SF2 لا مركزية لجوه. SF3: قاعدة حفرة الأسانسير.",
             "CF1: قاعدة مشتركة للعمودين CC2 + CD2 (المنفصلة كانت هتتداخل).",
             "أرضية البدروم: بلاطة على الأرض 15 سم بشبكة 5Ø10/م وش واحد فوق ردم مدكوك وبولي إيثيلين.",
             "الحائط الساند RW1 25 سم قاعد على السملة المحيطية TB1.",
             f"السملات كلها 30x60 سم: TB1 {tbtxt(F, 'tb1')} — TB2 {tbtxt(F, 'tb2')} (قطاعات في لوحة VIL-ST-ZZ-401).",
             "منسوب ظهر السملات = ظهر القواعد؛ السملة بتدخل جوه القاعدة بطول تماسك كامل."] + GEN_NOTES
    s.notes(BX1 + H(80), BY1 + H(10), notes, 2.2)
    return s.finish(((BX0 + BX1) / 2, (BY0 + BY1) / 2 - H(18)), 0)


def schedule_sheet():
    s = Sheet(f"{PROJECT_CODE}-ST-ZZ-501", "جدول الأعمدة والقواعد", "كل الأدوار", scale="—")
    storeys = [r["storey"] for r in next(iter(D["columns"].values()))["rows"]][::-1]
    names = {"BSMT": "البدروم", "1F-GF": "الأرضي", "2F-1F": "الأول", "3F-2F": "الثاني", "RF-3F": "الثالث"}
    cw, rh = H(44), H(13)
    x0, y0 = 0, 0
    heads = ["العمود", "المقاس"] + [names.get(st, st) for st in storeys]
    for k, hd in enumerate(heads):
        s.rect(x0 + k * cw, y0, x0 + (k + 1) * cw, y0 + rh, "GN-TEXT")
        s.text(x0 + (k + 0.5) * cw, y0 + rh / 2, hd, 3.0, "GN-TEXT")
    for r_i, (cname, c) in enumerate(D["columns"].items()):
        y = y0 - (r_i + 1) * rh
        cells = [cname, f"{c['b'] // 10}x{c['t'] // 10}"]
        bys = {r["storey"]: r for r in c["rows"]}
        for st in storeys:
            r = bys[st]
            cells.append(f"{(r['steel'] or '').split(' (')[0]}\n{r['ties']}\nPu={r['Pu']:.0f} kN")
        for k, cell in enumerate(cells):
            s.rect(x0 + k * cw, y, x0 + (k + 1) * cw, y + rh, "GN-TEXT")
            s.text(x0 + (k + 0.5) * cw, y + rh / 2 + (H(2) if "\n" in cell else 0), cell, 2.0, "GN-TEXT")
    s.notes(x0 + len(heads) * cw + H(110), y0 + rh, [
        "القيم من تصميم توافق الانفعالات (ECP 203-2020 بند 4-2-1) بالعزوم من تحليل الإطار المكافئ.",
        "الكانات: القطر والمسافة القصوى — تتقرب لـ 10 سم في منطقة الوصلات وتحت/فوق البلاطة بطول 50 سم.",
        "توزيع الأسياخ: الموضح في مذكرة الحسابات لكل عمود (عدد الأسياخ على كل وش).",
        "الوصلات بالتراكب في نص ارتفاع العمود — نسبة التسليح عند الوصلة لا تزيد عن الحد في الكود.",
        "القواعد: التسليح سفلي في الاتجاهين — 'بجنش 90°' يعني الأسياخ تتثني لفوق في أطرافها.",
        "أشاير الأعمدة في القواعد بنفس تسليح العمود + 3 كانات داخل القاعدة."] + GEN_NOTES, 2.2)
    total_w = len(heads) * cw
    # جدول القواعد تحت جدول الأعمدة
    fy0 = y0 - (len(D["columns"]) + 3) * rh
    fh = ["النوع", "B (م)", "L (م)", "h (مم)", "تسليح // L", "تسليح // B", "الأعمدة"]
    for k, hd in enumerate(fh):
        s.rect(x0 + k * cw, fy0, x0 + (k + 1) * cw, fy0 + rh, "GN-TEXT")
        s.text(x0 + (k + 0.5) * cw, fy0 + rh / 2, hd, 3.0, "GN-TEXT")
    F = D["foundation"]
    rows = [[t["type"], f"{t['B']:.2f}", f"{t['L']:.2f}", f"{t['h']:.0f}", (t["bars_L"] or "").split(" (")[0],
             (t["bars_B"] or "").split(" (")[0], ", ".join(t["cols"])] for t in F["types"]]
    for st in F["strips"]:
        r = st["results"]
        rows.append([st["name"], f"{st['x1'] - st['x0']:.2f}", f"{st['y1'] - st['y0']:.2f}", f"{st['h']:.0f}",
                     (r.get("bars_along_L") or r.get("long_bottom") or "").split(" (")[0],
                     (r.get("bars_along_B") or r.get("transverse_col1") or "").split(" (")[0],
                     "قلب السلم" if st["name"].startswith("SF") else "CC2 + CD2"])
    for r_i, row in enumerate(rows):
        y = fy0 - (r_i + 1) * rh
        for k, cell in enumerate(row):
            s.rect(x0 + k * cw, y, x0 + (k + 1) * cw, y + rh, "GN-TEXT")
            s.text(x0 + (k + 0.5) * cw, y + rh / 2, cell, 2.0, "GN-TEXT")
    return s.finish((total_w / 2, y0 - (len(D["columns"]) + len(rows) + 4) * rh / 2), 0)


def details_sheet():
    s = Sheet(f"{PROJECT_CODE}-ST-ZZ-401", "تفاصيل نموذجية", "كل الأدوار", scale="1:25 تقريبي")
    # قطاع الحائط الساند
    x, y = 0, 0
    s.rect(x, y, x + 250, y + 3300, "ST-WALL")
    s.rect(x - 25, y - 600, x + 275, y, "ST-BEAM")
    s.rect(x + 275, y - 150, x + 2500, y, "ST-SLAB")
    s.text(x + 300, y - 600 + H(2), "TB1 30x60", 2.2, align=TextEntityAlignment.MIDDLE_LEFT)
    s.rect(x - 900, y + 3300 - 240, x + 1500, y + 3300, "ST-SLAB")
    rw = D["retaining_wall"]["results"]
    s.text(x + H(25), y + 1800, f"RW1 25 سم\nداخلي: {rw.get('bottom', '').split(' (')[0]}\nخارجي: {rw.get('top', '').split(' (')[0]}"
           "\nأفقي: 6Ø10/م كل وش", 2.5, align=TextEntityAlignment.MIDDLE_LEFT)
    s.text(x + 300, y - 600 - H(6), "تفصيلة 1: قطاع في الحائط الساند والسملة المحيطية", 3.5)
    s.line(x - 2500, y + 1500, x, y + 1500, "GN-LEVEL")
    s.text(x - 2500, y + 1500 + H(3), "±0.00 أرض طبيعية", 2.2, align=TextEntityAlignment.MIDDLE_LEFT)
    # قطاع الكابولي
    x2 = 9000
    s.rect(x2, y + 2000, x2 + 4000, y + 2000 + T, "ST-SLAB")
    s.rect(x2 + 4000, y + 2000 - 300, x2 + 4400, y + 2000 + T + 300, "ST-COL", hatch=True)
    ct = D["cantilever"]["top"].split(" (")[0]
    s.line(x2 + 150, y + 2000 + T - 40, x2 + 4000 + 3300, y + 2000 + T - 40, "ST-RFT")
    s.text(x2 + 2000, y + 2000 + T + H(6), f"علوي: شبكة {MS.mesh_txt('top')} + إضافي "
           f"{add_bars(float(D['cantilever']['top'].split('(')[1].split(' ')[0]), 'top') or '—'} (= {ct}) — يمتد 3.4 م داخل البلاطة", 2.5)
    s.text(x2 + 2000, y + 2000 - H(22), f"تفصيلة 2: قطاع في البروز الأمامي (كابولي {D['cant_front']:.2f} م، بلاطة {T} مم)", 3.5)
    # قطاع فلات سلاب عند عمود
    x3 = 18000
    s.rect(x3, y + 2000, x3 + 6000, y + 2000 + T, "ST-SLAB")
    s.rect(x3 + 2750, y + 2000 - 800, x3 + 3250, y + 2000 + T + 800, "ST-COL", hatch=True)
    s.line(x3 + 3000 - 1900, y + 2000 + T - 40, x3 + 3000 + 1900, y + 2000 + T - 40, "ST-RFT")
    s.line(x3 + 100, y + 2000 + 40, x3 + 5900, y + 2000 + 40, "ST-RFT")
    s.text(x3 + 3000, y + 2000 + T + H(20), "علوي شريحة العمود: 0.33 L من محور العمود", 2.5)
    s.text(x3 + 3000, y + 2000 - H(22), "تفصيلة 4: قطاع نموذجي في الفلات سلاب عند عمود", 3.5)
    # تفصيلة 3: قطاع في البلاطة — الشبكتين + الإضافي + الكراسي (مقياس مكبر ×4)
    k = 4.0
    x4, y4, w4 = 0, -6500, 4000
    s.rect(x4, y4, x4 + w4, y4 + T * k, "ST-SLAB")
    cb, ct = 20 * k, 20 * k
    nb, db = MS.MESH["bottom"]
    nt, dt = MS.MESH["top"]
    yb, yt = y4 + cb + db * k / 2, y4 + T * k - ct - dt * k / 2
    s.line(x4 + 60, yb + db * k, x4 + w4 - 60, yb + db * k, "ST-RFT")
    s.line(x4 + 60, yt - dt * k, x4 + w4 - 60, yt - dt * k, "ST-RFT")
    for i in range(int(w4 / (1000 / nb * k / 4)) + 1):
        xx = x4 + 100 + i * (1000 / nb) * k / 4
        if xx < x4 + w4 - 60:
            s.msp.add_circle((xx, yb), db * k / 2, dxfattribs={"layer": "ST-RFT"})
    for i in range(int(w4 / (1000 / nt * k / 4)) + 1):
        xx = x4 + 100 + i * (1000 / nt) * k / 4
        if xx < x4 + w4 - 60:
            s.msp.add_circle((xx, yt), dt * k / 2, dxfattribs={"layer": "ST-RFT"})
    # كرسي
    cx_ = x4 + w4 * 0.55
    s.line(cx_ - 150, yb + db * k * 1.5, cx_, yt - dt * k * 1.5, "ST-RFT")
    s.line(cx_, yt - dt * k * 1.5, cx_ + 150, yb + db * k * 1.5, "ST-RFT")
    s.text(x4 + w4 + H(4), yt, f"شبكة علوية {MS.mesh_txt('top')} في الاتجاهين", 2.4, align=TextEntityAlignment.MIDDLE_LEFT)
    s.text(x4 + w4 + H(4), yb, f"شبكة سفلية {MS.mesh_txt('bottom')} في الاتجاهين", 2.4, align=TextEntityAlignment.MIDDLE_LEFT)
    s.text(x4 + w4 + H(4), (yb + yt) / 2, "كرسي Ø12 كل 1.0 م في الاتجاهين", 2.4, align=TextEntityAlignment.MIDDLE_LEFT)
    s.text(x4 + w4 / 2, y4 - H(6), f"تفصيلة 3: قطاع في البلاطة {T} مم (مكبر) — غطاء 20 مم تحت وفوق — "
           "الإضافي بيتحط بين أسياخ الشبكة في نفس الطبقة", 3.0)
    # تفصيلة 5: قطاعات السملات 30x60
    F = D["foundation"]
    for k_, (nm, key) in enumerate((("TB1", "tb1"), ("TB2", "tb2"))):
        sc = 4.0
        bx, by = 13000 + k_ * 4500, -7200
        bw_, bh_ = 300 * sc / 2, 600 * sc / 2
        s.rect(bx, by, bx + bw_, by + bh_, "ST-BEAM")
        c_ = 75 * sc / 2
        s.rect(bx + c_, by + c_, bx + bw_ - c_, by + bh_ - c_, "ST-RFT")
        n_, d_ = F[f"{key}_bars"]
        for row_y in (by + c_ + 30, by + bh_ - c_ - 30):
            for i in range(n_):
                xx = bx + c_ + 30 + i * (bw_ - 2 * c_ - 60) / max(n_ - 1, 1)
                s.msp.add_circle((xx, row_y), d_ * sc / 4, dxfattribs={"layer": "ST-RFT"})
        for side in (bx + c_ + 30, bx + bw_ - c_ - 30):
            s.msp.add_circle((side, by + bh_ / 2), 12 * sc / 4, dxfattribs={"layer": "ST-RFT"})
        s.text(bx + bw_ + H(3), by + bh_ - c_, f"{n_}Ø{d_} علوي", 2.3, align=TextEntityAlignment.MIDDLE_LEFT)
        s.text(bx + bw_ + H(3), by + bh_ / 2, "2Ø12 جانبي", 2.3, align=TextEntityAlignment.MIDDLE_LEFT)
        s.text(bx + bw_ + H(3), by + c_, f"{n_}Ø{d_} سفلي", 2.3, align=TextEntityAlignment.MIDDLE_LEFT)
        s.text(bx + bw_ + H(3), by + bh_ / 2 - H(5), "كانات Ø8@200 مقفولة", 2.3, align=TextEntityAlignment.MIDDLE_LEFT)
        s.text(bx + bw_ / 2, by - H(5), f"{nm} 30x60", 3.0)
    s.text(15200, -7200 - H(13), "تفصيلة 5: قطاعات السملات (غطاء 75 مم)", 3.5)
    s.notes(x3 + 6000 + H(110), y + 3300, [
        "السلم الرئيسي: بلاطة مائلة 16 سم — التسليح في مذكرة الحسابات (سلم طولي بحر 3.0 م).",
        "السلم الدائري (الأرضي → الأول): يحتاج تحليل حلزوني منفصل — مش متصمم في الإصدار ده.",
        "سقف غرفة الماكينة +17.50: بلاطة مصمتة 15 سم على حوائط القلب.",
        "الكمرات B1/B2/B3 حول فتحة السلم في سقف الأرضي: 30x60 ساقطة."] + GEN_NOTES, 2.2)
    return s.finish(((x3 + 6000) / 2 - 1500, y - 1800), 0)


def render(paths):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.BLACK)
    pdf = PdfPages(OUT / f"{PROJECT_CODE}-ST-drawings.pdf")
    for p in paths:
        doc = ezdxf.readfile(p)
        lay = doc.layouts.get("A1")
        fig = plt.figure(figsize=(33.1, 23.4))
        ax = fig.add_axes([0, 0, 1, 1])
        Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(lay, finalize=True)
        ax.set_xlim(0, 841)
        ax.set_ylim(0, 594)
        fig.set_size_inches(33.1, 23.4)
        fig.savefig(OUT / "png" / (p.stem + ".png"), dpi=72)
        pdf.savefig(fig)
        plt.close(fig)
        print("rendered", p.name, flush=True)
    pdf.close()


if __name__ == "__main__":
    paths = [grid_sheet(), foundation_sheet()]
    n = 103
    for code, arch, void, lvl in (("GF", "GF", False, "سقف البدروم +1.50"), ("01", "01", True, "سقف الأرضي +4.70"),
                                  ("02", "TYP", False, "سقف الأول والثاني +7.90/+11.10"),
                                  ("RF", "RF", False, "سقف الثالث (السطح) +14.30")):
        loc = {"GF": "GF", "01": "01", "02": "TYP", "RF": "RF"}[code]
        for face in ("bottom", "top"):
            paths.append(slab_sheet(code, face, f"{PROJECT_CODE}-ST-{loc}-{n}", lvl, arch, void))
            n += 1
    paths += [details_sheet(), schedule_sheet()]
    print("\n".join(p.name for p in paths))
    if "--no-render" not in sys.argv:
        render(paths)
