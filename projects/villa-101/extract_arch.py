"""استخراج خلفية المعماري لكل دور من ملف المعماري DXF → out/arch_underlay.json

الإحداثيات بالمليمتر بالنسبة لتقاطع المحورين A/1 الإنشائيين.
المستبعد: الأبعاد، النصوص، الهاتشات، وأي طبقة إنشائية قديمة (طلب المستخدم: شغل إنشائي جديد على المعماري فقط).

python3 extract_arch.py path/to/architecture.dxf
"""
import json
import logging
import math
import sys
from pathlib import Path

import ezdxf

logging.disable(logging.WARNING)
OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)

# ركن الجسم الرئيسي (وش الحائط الخارجي يسار-تحت) لكل مسقط في ملف المعماري (متر)، والمحور A/1 = الركن + 0.20
PLANS = {
    "B1": {"corner": (663.345, 130.918), "title": "مسقط البدروم"},
    "GF": {"corner": (598.965, 130.936), "title": "مسقط الدور الأرضي"},
    "01": {"corner": (676.985, 82.006), "title": "مسقط الدور الأول"},
    "TYP": {"corner": (652.617, 81.973), "title": "مسقط الدور الثاني والثالث"},
    "RF": {"corner": (471.938, 127.037), "title": "مسقط السطح"},
}
WIN = (-4.0, -6.5, 23.0, 18.5)  # نافذة الاستخراج حول الجسم (متر من الركن)
SKIP_TYPES = {"DIMENSION", "ARC_DIMENSION", "TEXT", "MTEXT", "HATCH", "ATTRIB", "ATTDEF", "POINT", "LEADER",
              "MLEADER", "SOLID", "WIPEOUT", "IMAGE", "VIEWPORT", "REGION"}
SKIP_LAYER_KEYS = ("DIM", "TEXT", "TXT", "level", "Layer6", "TABL", "col", "column", "fram", "SECTION",
                   "التسليح", "أعمدة", "RFT", "rft", "Slab", "slab", "BEAM", "حرؤف", "ابعاد", "LIGHTING", "سلك",
                   "مواسير", "Furn", "3DJORDAN", "BORDER", "REF", "WRITE", "COTA", "dimen", "axistext", "TAB")


def keep_layer(name):
    return not any(k in name for k in SKIP_LAYER_KEYS)


def prims(e, out):
    t = e.dxftype()
    if t == "LINE":
        out.append(["L", [e.dxf.start.x, e.dxf.start.y, e.dxf.end.x, e.dxf.end.y]])
    elif t == "ARC":
        out.append(["A", [e.dxf.center.x, e.dxf.center.y, e.dxf.radius, e.dxf.start_angle, e.dxf.end_angle]])
    elif t == "CIRCLE":
        out.append(["C", [e.dxf.center.x, e.dxf.center.y, e.dxf.radius]])
    elif t in ("LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE"):
        try:
            pts = [(p[0], p[1]) for p in e.flattening(0.01)] if t != "LWPOLYLINE" else None
            if t == "LWPOLYLINE":
                pts = [(p[0], p[1]) for p in ezdxf.path.make_path(e).flattening(0.01)]
            if pts and len(pts) > 1:
                out.append(["P", [c for p in pts for c in p]])
        except Exception:
            pass
    elif t == "INSERT":
        try:
            for v in e.virtual_entities():
                if v.dxftype() not in SKIP_TYPES:
                    prims(v, out)
        except Exception:
            pass


def main(src):
    doc = ezdxf.readfile(src)
    msp = doc.modelspace()
    from ezdxf import bbox
    ents = []
    for e in msp:
        if e.dxftype() in SKIP_TYPES or not keep_layer(e.dxf.layer):
            continue
        try:
            b = bbox.extents([e], fast=True)
        except Exception:
            continue
        if b.has_data:
            ents.append((e, b))
    res = {}
    for code, p in PLANS.items():
        cx, cy = p["corner"]
        x0, y0, x1, y1 = cx + WIN[0], cy + WIN[1], cx + WIN[2], cy + WIN[3]
        ox, oy = cx + 0.20, cy + 0.20
        out = []
        for e, b in ents:
            if b.extmin.x >= x0 and b.extmax.x <= x1 and b.extmin.y >= y0 and b.extmax.y <= y1:
                raw = []
                prims(e, raw)
                for kind, v in raw:
                    if kind == "L":
                        out.append(["L", [round((v[0] - ox) * 1000), round((v[1] - oy) * 1000),
                                          round((v[2] - ox) * 1000), round((v[3] - oy) * 1000)]])
                    elif kind in ("A", "C"):
                        r = [round((v[0] - ox) * 1000), round((v[1] - oy) * 1000), round(v[2] * 1000)] + v[3:]
                        out.append([kind, r])
                    else:
                        pts = v
                        out.append(["P", [round((pts[k] - (ox if k % 2 == 0 else oy)) * 1000) for k in range(len(pts))]])
        res[code] = {"title": p["title"], "prims": out}
        print(code, p["title"], len(out))
    (OUT / "arch_underlay.json").write_text(json.dumps(res), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
