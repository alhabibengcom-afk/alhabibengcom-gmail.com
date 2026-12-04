"""التعرف على العناصر من الرسمة بـ 3 طرق، وتحويلها لعناصر في المشروع.

1. layer: المستطيل على layer مربوط بنوع عنصر (قالب المكتب أو ربط من المستخدم).
2. text: كتابة زي C1 أو F2 جوه المستطيل أو جنبه.
3. manual: المستخدم يحدد مستطيلات ويديها نوع واسم.

اليدوي بيغلب الكتابة، والـ layer بيغلب الكتابة في النوع.
"""
from __future__ import annotations

import math
import os
import re
from collections import OrderedDict
from dataclasses import dataclass, field

from ..gui.schema import new_element, unique_name
from .reader import Drawing, Rect

PREFIX_TYPE = {"C": "column", "F": "footing", "B": "beam", "S": "slab"}
TYPE_PREFIX = {v: k for k, v in PREFIX_TYPE.items()}

# قالب المكتب للرسومات الجديدة
STANDARD_LAYERS = OrderedDict([
    ("S-COLUMN", ("column", 1)),
    ("S-FOOTING", ("footing", 3)),
    ("S-BEAM", ("beam", 5)),
    ("S-SLAB", ("slab", 8)),
])
# أسماء layers قوالب المكتب (AH-template و AH-Layers)
OFFICE_LAYER_ALIASES = {
    "S-COL": "column", "ST-COL": "column",
    "S-FNDN": "footing", "ST-FNDN": "footing",
    # S-BEAM و S-SLAB موجودين في القالب القياسي؛ ST-* من AH-Layers
    "ST-BEAM": "beam", "ST-SLAB": "slab",
}
DEFAULT_LAYER_MAP = {name: kind for name, (kind, _color) in STANDARD_LAYERS.items()}
DEFAULT_LAYER_MAP.update(OFFICE_LAYER_ALIASES)

LABEL_RE = re.compile(r"^\s*(?P<prefix>[CFBS])\s*[-_.]?\s*(?P<num>\d{1,3}[A-Z]?)(?![\dA-Z])", re.I)
SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[xX×*]\s*(\d+(?:\.\d+)?)")
LABEL_TOL_MIN = 0.5      # م — أقل مسافة مسموحة بين الكتابة والمستطيل
LABEL_TOL_FACTOR = 0.75  # × الضلع الطويل
DIM_ROUND = 0.01         # م — تقريب الأبعاد للتجميع
SIZE_TOL = 0.011         # م — فرق مسموح بين الأبعاد المكتوبة والمرسومة
SIZE_PENALTY = 0.1       # وزن حجم المستطيل في اختيار صاحب الكتابة
# أكبر ضلع معقول لكل نوع (م): الكتابة ما تتربطش بمستطيل أكبر من كده (زي إطار اللوحة)
KIND_MAX_LONG = {"column": 3.0, "footing": 12.0, "beam": 25.0, "slab": 40.0}


@dataclass
class Candidate:
    rect: Rect
    kind: str | None = None
    label: str | None = None
    source: str = ""          # layer / text / layer+text / manual
    notes: list[str] = field(default_factory=list)

    @property
    def assigned(self) -> bool:
        return self.kind is not None


def parse_label(text: str) -> tuple[str, str] | None:
    """'C1' → ('column', 'C1'). أي كتابة مش بادئة بحرف عنصر + رقم بتترجع None."""
    m = LABEL_RE.match(text)
    if not m:
        return None
    prefix = m.group("prefix").upper()
    return PREFIX_TYPE[prefix], f"{prefix}{m.group('num').upper()}"


def parse_size(text: str) -> tuple[float, float] | None:
    """'25x50' (سم) أو '250x500' (مم) → أبعاد بالمتر مرتبة."""
    m = SIZE_RE.search(text)
    if not m:
        return None
    a, b = float(m.group(1)), float(m.group(2))
    if a <= 0 or b <= 0:
        return None
    div = 100.0 if max(a, b) < 200 else 1000.0
    return tuple(sorted((a / div, b / div)))  # type: ignore[return-value]


def _tol(r: Rect) -> float:
    return max(LABEL_TOL_MIN, LABEL_TOL_FACTOR * r.long)


def recognize(d: Drawing, layer_map: dict[str, str] | None = None, use_text: bool = True) -> list[Candidate]:
    lm = {k.upper(): v for k, v in (DEFAULT_LAYER_MAP if layer_map is None else layer_map).items() if v}
    cands = [Candidate(r) for r in d.rects]
    for c in cands:
        kind = lm.get(c.rect.layer.upper())
        if kind:
            c.kind, c.source = kind, "layer"

    if use_text:
        # كل كتابة بتروح لأقرب مستطيل في حدود المسافة المسموحة
        best: dict[int, tuple[float, str, str]] = {}
        for t in d.texts:
            parsed = parse_label(t.text)
            if not parsed:
                continue
            kind, label = parsed
            nearest = None
            for i, c in enumerate(cands):
                if (c.kind and c.kind != kind) or c.rect.long > KIND_MAX_LONG[kind]:
                    continue
                dist = c.rect.distance(t.x, t.y)
                # الدرجة = المسافة + جزء من حجم المستطيل: لو الكتابة جوه عمود جوه قاعدة جوه إطار اللوحة،
                # الأصغر هو المقصود، والإطار الكبير ما ياخدش كتابة العناصر اللي جواه
                key = dist + SIZE_PENALTY * math.sqrt(c.rect.short * c.rect.long)
                if dist <= _tol(c.rect) and (nearest is None or key < nearest[0]):
                    nearest = (key, i)
            if nearest and (nearest[1] not in best or nearest[0] < best[nearest[1]][0]):
                best[nearest[1]] = (nearest[0], kind, label)
        for i, (_dist, kind, label) in best.items():
            c = cands[i]
            c.label = label
            if c.kind is None:
                c.kind, c.source = kind, "text"
            else:
                c.source = "layer+text"

        # مراجعة الأبعاد المكتوبة (زي 25x50) مع المرسومة
        for t in d.texts:
            size = parse_size(t.text)
            if not size:
                continue
            for c in cands:
                if c.assigned and c.rect.distance(t.x, t.y) <= _tol(c.rect):
                    drawn = (round(c.rect.short, 3), round(c.rect.long, 3))
                    if abs(drawn[0] - size[0]) > SIZE_TOL or abs(drawn[1] - size[1]) > SIZE_TOL:
                        c.notes.append(f"المكتوب {t.text!r} مختلف عن المرسوم "
                                       f"{drawn[0] * 100:.0f}×{drawn[1] * 100:.0f} سم")
    return cands


def assign_manual(cands: list[Candidate], rect_ids: set[str], kind: str | None, label: str | None) -> int:
    """تعيين يدوي لمجموعة مستطيلات. kind=None بيلغي التعيين."""
    n = 0
    for c in cands:
        if c.rect.id in rect_ids:
            c.kind = kind
            c.label = (label or "").strip() or None if kind else None
            c.source = "manual" if kind else ""
            n += 1
    return n


@dataclass
class Group:
    kind: str
    label: str | None
    short: float
    long: float
    members: list[Candidate]


def group_candidates(cands: list[Candidate]) -> list[Group]:
    groups: "OrderedDict[tuple, Group]" = OrderedDict()
    for c in cands:
        if not c.assigned:
            continue
        s = round(c.rect.short / DIM_ROUND) * DIM_ROUND
        L = round(c.rect.long / DIM_ROUND) * DIM_ROUND
        key = (c.kind, c.label, round(s, 3), round(L, 3))
        g = groups.get(key)
        if g is None:
            groups[key] = Group(c.kind, c.label, round(s, 3), round(L, 3), [c])
        else:
            g.members.append(c)
    order = list(PREFIX_TYPE.values())
    return sorted(groups.values(), key=lambda g: (order.index(g.kind), g.label or "~", g.short, g.long))


def groups_to_elements(groups: list[Group], existing_names: list[str], drawing_path: str = "") -> tuple[list[dict], list[str]]:
    """عناصر جاهزة للمشروع (أبعاد وعدد من الرسمة، والتسليح والارتفاعات افتراضية)."""
    names = list(existing_names)
    elements, warnings = [], []
    labels_seen: dict[str, int] = {}
    for g in groups:
        labels_seen[g.label or ""] = labels_seen.get(g.label or "", 0) + 1
    for g in groups:
        el = new_element(g.kind, names)
        if g.label:
            name = g.label
            if labels_seen[g.label] > 1:
                name = f"{g.label} ({g.short * 100:.0f}×{g.long * 100:.0f})"
                warnings.append(f"{g.label}: نفس الاسم بأبعاد مختلفة في الرسمة، اتفصلوا لعناصر منفصلة.")
            if name in names:
                name = unique_name(g.kind, names) if not g.label else f"{name}-{len(names)}"
            el["name"] = name
        else:
            el["name"] = f"{TYPE_PREFIX[g.kind]}?{g.short * 100:.0f}x{g.long * 100:.0f}"
            if el["name"] in names:
                el["name"] = unique_name(g.kind, names)
        names.append(el["name"])
        el["count"] = len(g.members)
        if g.kind == "column":
            el["b"], el["t"] = g.short, g.long
        elif g.kind == "footing":
            el["B"], el["L"] = g.short, g.long
        elif g.kind == "beam":
            el["b"], el["length"] = g.short, g.long
        elif g.kind == "slab":
            el["ly"], el["lx"] = g.short, g.long
        el["source"] = {
            "dxf": os.path.basename(drawing_path),
            "method": sorted({m.source for m in g.members}),
            "handles": [m.rect.id for m in g.members],
        }
        for m in g.members:
            for note in m.notes:
                warnings.append(f"{el['name']}: {note}")
        elements.append(el)
    return elements, warnings


def summary(cands: list[Candidate]) -> dict[str, int]:
    out = {"total": len(cands), "assigned": 0, "layer": 0, "text": 0, "layer+text": 0, "manual": 0}
    for c in cands:
        if c.assigned:
            out["assigned"] += 1
            out[c.source] = out.get(c.source, 0) + 1
    return out


def rect_angle(r: Rect) -> float:
    (x0, y0), (x1, y1) = r.points[:2]
    return math.degrees(math.atan2(y1 - y0, x1 - x0))
