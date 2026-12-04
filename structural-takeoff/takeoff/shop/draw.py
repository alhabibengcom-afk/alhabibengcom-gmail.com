"""رسم لوحة تسليح البلاطة (DXF بالمتر) + جدول تفريد الحديد على اللوحة."""
from __future__ import annotations

from collections import defaultdict
from datetime import date

import ezdxf
from ezdxf.enums import TextEntityAlignment

from ..rebar import BarItem
from .slab import MarkGroup, Pt

LAYERS = {
    "S-SLAB-EDGE": 7, "S-OPENING": 2, "S-RFT-BOT-X": 1, "S-RFT-BOT-Y": 5, "S-RFT-TOP-X": 6, "S-RFT-TOP-Y": 3,
    "S-RFT-TXT": 7, "S-BBS": 7, "S-SHEET-TEXT": 7,
}
TXT = 0.15          # م: ارتفاع كتابة أرقام الأسياخ
BBS_TXT = 0.20
ROW = 0.45
COLS = (("MARK", 1.3), ("DIA", 0.8), ("SHAPE", 1.6), ("CUT L (mm)", 1.6), ("NO.", 0.9), ("TOTAL L (m)", 1.6),
        ("WEIGHT (kg)", 1.6))


def _text(msp, txt: str, at: Pt, h: float, layer: str, rot: float = 0.0, align=TextEntityAlignment.MIDDLE_CENTER):
    t = msp.add_text(txt, height=h, rotation=rot, dxfattribs={"layer": layer})
    t.set_placement(at, align=align)
    return t


def _poly(msp, pts: list[Pt], layer: str, dx: float):
    msp.add_lwpolyline([(x + dx, y) for x, y in pts], close=True, dxfattribs={"layer": layer})


def _plan(msp, outline, holes, groups: list[MarkGroup], layer: str, dx: float, title: str) -> None:
    _poly(msp, outline, "S-SLAB-EDGE", dx)
    for h in holes:
        _poly(msp, h, "S-OPENING", dx)
        xs, ys = [p[0] for p in h], [p[1] for p in h]
        msp.add_line((min(xs) + dx, min(ys)), (max(xs) + dx, max(ys)), dxfattribs={"layer": "S-OPENING"})
        msp.add_line((min(xs) + dx, max(ys)), (max(xs) + dx, min(ys)), dxfattribs={"layer": "S-OPENING"})
    for g in groups:
        if g.layer != layer:
            continue
        lyr = f"S-RFT-{'BOT' if layer == 'B' else 'TOP'}-{g.axis.upper()}"
        for pc in g.pieces:
            r = pc.run
            ux, uy = ((r.end[0] - r.start[0]) / r.length, (r.end[1] - r.start[1]) / r.length)
            a = (r.start[0] + ux * pc.start + dx, r.start[1] + uy * pc.start)
            b = (a[0] + ux * pc.length, a[1] + uy * pc.length)
            msp.add_line(a, b, dxfattribs={"layer": lyr})
        # رقم السيخ على أوسط قطعة في المجموعة
        pc = g.pieces[len(g.pieces) // 2]
        r = pc.run
        ux, uy = ((r.end[0] - r.start[0]) / r.length, (r.end[1] - r.start[1]) / r.length)
        mid = (r.start[0] + ux * (pc.start + pc.length / 2) + dx - uy * TXT * 0.8,
               r.start[1] + uy * (pc.start + pc.length / 2) + ux * TXT * 0.8)
        _text(msp, f"{g.mark} ({g.count})", mid, TXT, "S-RFT-TXT", 0.0 if g.axis == "x" else 90.0)
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    _text(msp, title, ((min(xs) + max(xs)) / 2 + dx, min(ys) - 2.0), 0.6, "S-SHEET-TEXT")


def _bbs_table(msp, items: list[BarItem], x0: float, y0: float) -> float:
    """جدول BBS ابتداءً من (x0, y0) لتحت. بيرجّع آخر y."""
    width = sum(w for _, w in COLS)
    y = y0
    _text(msp, "BAR BENDING SCHEDULE", (x0 + width / 2, y + 0.5), 0.35, "S-BBS")

    def row(values, bold=False):
        nonlocal y
        x = x0
        for (_, w), v in zip(COLS, values):
            _text(msp, str(v), (x + w / 2, y - ROW / 2), BBS_TXT * (1.1 if bold else 1), "S-BBS")
            x += w
        msp.add_line((x0, y - ROW), (x0 + width, y - ROW), dxfattribs={"layer": "S-BBS"})
        y -= ROW

    msp.add_line((x0, y), (x0 + width, y), dxfattribs={"layer": "S-BBS"})
    top = y
    row([c for c, _ in COLS], bold=True)
    by_dia: dict[float, float] = defaultdict(float)
    for it in items:
        row([it.mark, f"T{it.dia:g}", "STRAIGHT" if it.shape == "مستقيم" else it.shape,
             f"{it.cut_length * 1000:.0f}", it.total_bars, f"{it.total_length:.1f}", f"{it.weight:.1f}"])
        by_dia[it.dia] += it.weight
    x = x0
    for _, w in ((None, 0),) + COLS:
        x += w
        msp.add_line((x, top), (x, y), dxfattribs={"layer": "S-BBS"})
    y -= ROW
    for dia in sorted(by_dia):
        row(["", f"T{dia:g}", "", "", "", "TOTAL", f"{by_dia[dia]:.1f}"])
    row(["", "", "", "", "", "GRAND TOTAL", f"{sum(by_dia.values()):.1f}"], bold=True)
    return y


def write_slab_sheet(path: str, outline: list[Pt], holes: list[list[Pt]], groups: list[MarkGroup],
                     items: list[BarItem], title: str, notes: list[str]) -> None:
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 6          # متر
    for name, color in LAYERS.items():
        doc.layers.add(name, color=color)
    msp = doc.modelspace()
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    w = max(xs) - min(xs)
    layers = sorted({g.layer for g in groups})
    gap = 15.0
    for i, layer in enumerate(layers):
        name = "BOTTOM MESH" if layer == "B" else "TOP MESH"
        _plan(msp, outline, holes, groups, layer, i * (w + gap), f"{title} - {name}")
    bx = min(xs) + len(layers) * (w + gap)
    y = _bbs_table(msp, items, bx, max(ys))
    y -= 1.0
    for line in [title, f"GENERATED {date.today().isoformat()} - FOR REVIEW BY RESPONSIBLE ENGINEER"] + notes:
        _text(msp, line, (bx, y), 0.22, "S-SHEET-TEXT", align=TextEntityAlignment.MIDDLE_LEFT)
        y -= 0.45
    doc.saveas(path)

