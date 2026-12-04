"""قالب DXF بأسماء layers ثابتة للرسومات الجديدة، عشان البرنامج يحصرها لوحده."""
from __future__ import annotations

import ezdxf

from .reader import INSUNITS
from .recognize import STANDARD_LAYERS

GUIDE = [
    "STRUCTURAL TAKEOFF TEMPLATE",
    "Draw each element as a CLOSED rectangle (polyline) on its layer:",
    "S-COLUMN = columns | S-FOOTING = isolated footings | S-BEAM = beams | S-SLAB = slab panels",
    "Put the element label (C1, F2, B3, S1) inside or next to the rectangle, on any layer.",
    "Optional size text next to it (25x50) is checked against the drawn size.",
]


def write_template(path: str, units: str = "mm") -> None:
    codes = {v: k for k, v in INSUNITS.items()}
    if units not in codes:
        raise ValueError(f"وحدة غير معروفة: {units}")
    doc = ezdxf.new("R2013", setup=True)
    doc.header["$INSUNITS"] = codes[units]
    for name, (_kind, color) in STANDARD_LAYERS.items():
        doc.layers.add(name, color=color)
    doc.layers.add("S-TEXT", color=7)
    msp = doc.modelspace()
    scale = {"mm": 1000, "cm": 100, "m": 1, "in": 39.37, "ft": 3.281}[units]
    h = 0.25 * scale
    for i, line in enumerate(GUIDE):
        msp.add_text(line, dxfattribs={"layer": "S-TEXT", "height": h}).set_placement((0, -i * 1.6 * h))
    # مثال: عمود 25×50 سم عليه اسمه
    w, d = 0.25 * scale, 0.50 * scale
    y0 = -len(GUIDE) * 1.6 * h - d - h
    msp.add_lwpolyline([(0, y0), (w, y0), (w, y0 + d), (0, y0 + d)], close=True,
                       dxfattribs={"layer": "S-COLUMN"})
    msp.add_text("C1", dxfattribs={"layer": "S-TEXT", "height": h}).set_placement((w + 0.1 * scale, y0 + d / 2))
    doc.saveas(path)
