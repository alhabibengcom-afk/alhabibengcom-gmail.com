"""تسليح البلاطات للرسومات التنفيذية: شبكة على شكل البلاطة الحقيقي (غير منتظم، بفتحات) + جدول تفريد.

كل سيخ بيتحسب لوحده: خط موازي للمحور كل مسافة ثابتة، بيتقطع على حدود البلاطة والفتحات،
وبيتخصم منه الغطاء عند الطرفين، والأطول من السيخ التجاري بيتضاف له وصلات.
الأسياخ اللي ليها نفس القطر والاتجاه والطول (بعد التقريب) بتاخد نفس رقم السيخ.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from ..rebar import BarItem

Pt = tuple[float, float]

ROUND_UP = 0.25          # م: خطوة تقريب أطوال القص (أرقام أسياخ أقل في الموقع)
MIN_BAR = 0.30           # م: أقصر سيخ يتحط (أقصر من كده = ركن صغير بيتغطى بالحديد الإضافي)

MESH_RE = re.compile(r"T\s*(\d{1,2})\s*@\s*(\d{2,4})", re.I)
BAR_LABEL_RE = re.compile(
    r"(?P<n>\d+)\s*T\s*(?P<dia>\d{1,2})\s*@\s*(?P<s>\d+(?:\.\d+)?)\s*(?P<e>\(E\))?\s*"
    r"L\s*=\s*(?P<L>\d+)\s*(?P<pos>\((?:TOP|BOT|BOTTOM|T&B)\))?", re.I)


@dataclass
class Run:
    """سيخ واحد مرسوم (ممكن يكون فيه وصلات)."""
    layer: str            # B سفلي / T علوي
    axis: str             # x / y
    dia: float
    start: Pt
    end: Pt

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)


@dataclass
class Piece:
    """قطعة قص واحدة من سيخ (السيخ الطويل = أسياخ تجارية كاملة متوصلة + قطعة قفل)."""
    run: Run
    start: float          # م من بداية السيخ
    length: float


@dataclass
class MarkGroup:
    mark: str
    layer: str
    axis: str
    dia: float
    length: float                       # طول القص المقرب
    pieces: list[Piece] = field(default_factory=list)
    spacing: float = 0.0                # مم

    @property
    def count(self) -> int:
        return len(self.pieces)


def _crossings(y: float, polys: list[list[Pt]]) -> list[float]:
    xs = []
    for poly in polys:
        for i in range(len(poly)):
            (x1, y1), (x2, y2) = poly[i - 1], poly[i]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
    return sorted(xs)


def mesh_runs(outline: list[Pt], holes: list[list[Pt]], dia: float, spacing_mm: float, axis: str,
              cover_mm: float, layer: str) -> list[Run]:
    """أسياخ شبكة في اتجاه واحد على بلاطة بأي شكل. axis="x" يعني الأسياخ موازية لمحور X."""
    if spacing_mm <= 0:
        raise ValueError("المسافة بين الأسياخ لازم تكون أكبر من صفر")
    c, s = cover_mm / 1000.0, spacing_mm / 1000.0

    def sw(p: Pt) -> Pt:                       # نشتغل دايماً على خطوط أفقية
        return p if axis == "x" else (p[1], p[0])

    polys = [[sw(p) for p in outline]] + [[sw(p) for p in h] for h in holes]
    ys = [p[1] for p in polys[0]]
    y, y_end = min(ys) + c, max(ys) - c
    runs = []
    while y <= y_end + 1e-9:
        xs = _crossings(y, polys)
        for x0, x1 in zip(xs[0::2], xs[1::2]):
            a, b = x0 + c, x1 - c
            if b - a >= MIN_BAR:
                runs.append(Run(layer, axis, dia, sw((a, y)), sw((b, y))))
        y += s
    return runs


def cut_run(run: Run, lap_m: float, stock_m: float) -> list[Piece]:
    """تقسيم السيخ: أسياخ تجارية كاملة متداخلة بطول الوصلة، والباقي قطعة قفل في الآخر."""
    L = run.length
    if L <= stock_m + 1e-9:
        return [Piece(run, 0.0, L)]
    if lap_m >= stock_m:
        raise ValueError(f"طول الوصلة {lap_m:.2f} م أكبر من طول السيخ التجاري {stock_m:.2f} م")
    pieces, pos = [], 0.0
    while L - pos > stock_m + 1e-9:
        pieces.append(Piece(run, pos, stock_m))
        pos += stock_m - lap_m
    pieces.append(Piece(run, pos, L - pos))
    return pieces


def group_marks(runs: list[Run], lap_m: float, stock_m: float, spacing_mm: float = 0.0,
                prefix: str = "", step: float = ROUND_UP) -> list[MarkGroup]:
    """أرقام الأسياخ: نفس الطبقة والاتجاه والقطر وطول القص المقرب بالـ step
    (السيخ المنفرد لتحت عشان الغطاء، وقطعة القفل لفوق والزيادة في الوصلة)."""
    groups: dict[tuple, MarkGroup] = {}
    for r in runs:
        pieces = cut_run(r, lap_m, stock_m)
        for pc in pieces:
            if len(pieces) == 1:      # سيخ لوحده: تقريب لتحت عشان الغطاء ما يقلش
                L = max(math.floor(pc.length / step + 1e-6) * step, step)
            else:                     # قطعة قفل: تقريب لفوق والزيادة بتروح في الوصلة
                L = min(math.ceil(pc.length / step - 1e-6) * step, stock_m)
            key = (r.layer, r.axis, r.dia, round(L, 3))
            if key not in groups:
                groups[key] = MarkGroup("", r.layer, r.axis, r.dia, round(L, 3), spacing=spacing_mm)
            groups[key].pieces.append(pc)
    out = sorted(groups.values(), key=lambda g: (g.layer, g.axis, -g.dia, -g.length))
    counters: dict[str, int] = {}
    for g in out:
        k = f"{prefix}{g.layer}{g.axis.upper()}"
        counters[k] = counters.get(k, 0) + 1
        g.mark = f"{k}{counters[k]:02d}"
    return out


def to_bbs(groups: list[MarkGroup], element: str, stock_m: float) -> list[BarItem]:
    layer_txt = {"B": "شبكة سفلية", "T": "شبكة علوية"}
    items = []
    for g in groups:
        desc = f"{layer_txt.get(g.layer, g.layer)} اتجاه {g.axis.upper()} T{g.dia:g}@{g.spacing:g}"
        it = BarItem(element, g.mark, desc, g.dia, "مستقيم", [g.length], g.count, 1)
        it.stock_m = stock_m
        items.append(it)
    return items


@dataclass
class ExtraBar:
    """حديد إضافي من كتابة على اللوحة زي 10T16@125 L=4950 (TOP)."""
    label: str
    n: int
    dia: float
    spacing: float
    length: float
    layer: str
    at: Pt | None = None


def parse_bar_label(text: str, at: Pt | None = None) -> ExtraBar | None:
    m = BAR_LABEL_RE.search(text)
    if not m:
        return None
    pos = (m.group("pos") or "").upper()
    layer = "B" if "BOT" in pos else ("T&B" if "T&B" in pos else "T")
    return ExtraBar(m.group(0).strip(), int(m.group("n")), float(m.group("dia")), float(m.group("s")),
                    int(m.group("L")) / 1000.0, layer, at)


def extra_bbs(extras: list[ExtraBar], element: str, lap_m: float, stock_m: float) -> list[BarItem]:
    items = []
    for i, e in enumerate(extras, 1):
        layers = 2 if e.layer == "T&B" else 1
        it = BarItem(element, f"A{i:02d}", f"حديد إضافي {e.label}", e.dia, "مستقيم", [e.length],
                     e.n * layers, 1)
        it.apply_laps(lap_m, stock_m)
        items.append(it)
    return items


def mesh_shop(outline: list[Pt], holes: list[list[Pt]], dia: float, spacing_mm: float, cover_mm: float,
              lap_m: float, stock_m: float, element: str, layers: str = "BT",
              step: float = ROUND_UP) -> tuple[list[MarkGroup], list[BarItem]]:
    """الشبكة كاملة (سفلي/علوي × X/Y) → أرقام أسياخ + سطور BBS."""
    runs = [r for lyr in layers for ax in "xy"
            for r in mesh_runs(outline, holes, dia, spacing_mm, ax, cover_mm, lyr)]
    groups = group_marks(runs, lap_m, stock_m, spacing_mm, step=step)
    return groups, to_bbs(groups, element, stock_m)


def parse_mesh(text: str) -> tuple[float, float] | None:
    """T10@300 → (10, 300)."""
    m = MESH_RE.search(text or "")
    return (float(m.group(1)), float(m.group(2))) if m else None
