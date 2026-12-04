"""قراءة ملف DXF: المستطيلات المقفولة، الكتابة، وخطوط العرض.

كل الإحداثيات والأبعاد بترجع بالمتر بعد التحويل من وحدة الرسمة.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import ezdxf
from ezdxf.entities import DXFGraphic

# $INSUNITS → متر
UNIT_SCALES = {"mm": 0.001, "cm": 0.01, "m": 1.0, "in": 0.0254, "ft": 0.3048}
INSUNITS = {1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m"}

RECT_ANGLE_TOL = 0.02       # |cos| بين ضلعين متجاورين
MIN_SIDE, MAX_SIDE = 0.05, 60.0   # م — أصغر وأكبر ضلع لمستطيل يتاخد في الاعتبار
MAX_DEPTH = 6               # أقصى عمق للبلوكات المتداخلة
MAX_SEGMENTS = 400_000      # حد خطوط العرض


@dataclass
class Rect:
    id: str
    layer: str
    points: list[tuple[float, float]]   # 4 رؤوس بالمتر

    @property
    def sides(self) -> tuple[float, float]:
        (x0, y0), (x1, y1), (x2, y2) = self.points[:3]
        return math.hypot(x1 - x0, y1 - y0), math.hypot(x2 - x1, y2 - y1)

    @property
    def short(self) -> float:
        return min(self.sides)

    @property
    def long(self) -> float:
        return max(self.sides)

    @property
    def center(self) -> tuple[float, float]:
        return (sum(p[0] for p in self.points) / 4, sum(p[1] for p in self.points) / 4)

    def contains(self, x: float, y: float) -> bool:
        sign = None
        for i in range(4):
            (ax, ay), (bx, by) = self.points[i], self.points[(i + 1) % 4]
            cross = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
            if abs(cross) < 1e-12:
                continue
            s = cross > 0
            if sign is None:
                sign = s
            elif s != sign:
                return False
        return True

    def distance(self, x: float, y: float) -> float:
        if self.contains(x, y):
            return 0.0
        best = math.inf
        for i in range(4):
            (ax, ay), (bx, by) = self.points[i], self.points[(i + 1) % 4]
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L2))
            best = min(best, math.hypot(x - (ax + t * dx), y - (ay + t * dy)))
        return best


@dataclass
class Text:
    text: str
    x: float
    y: float
    layer: str
    height: float


@dataclass
class Drawing:
    path: str
    units: str
    scale: float
    rects: list[Rect] = field(default_factory=list)
    texts: list[Text] = field(default_factory=list)
    segments: list[tuple[float, float, float, float]] = field(default_factory=list)
    layers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def rect(self, rid: str) -> Rect:
        for r in self.rects:
            if r.id == rid:
                return r
        raise KeyError(rid)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        xs = [p for s in self.segments for p in (s[0], s[2])]
        ys = [p for s in self.segments for p in (s[1], s[3])]
        if not xs:
            return (0.0, 0.0, 1.0, 1.0)
        return (min(xs), min(ys), max(xs), max(ys))


def detect_units(doc) -> str | None:
    return INSUNITS.get(int(doc.header.get("$INSUNITS", 0)))


def _rectangle(pts: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
    """يرجع 4 رؤوس لو النقط بتكوّن مستطيل (حتى لو مايل)."""
    clean: list[tuple[float, float]] = []
    for p in pts:
        if not clean or math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 1e-9:
            clean.append(p)
    if len(clean) > 1 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) <= 1e-9:
        clean.pop()
    if len(clean) != 4:
        return None
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = clean[i - 1], clean[i], clean[(i + 1) % 4]
        u, v = (ax - bx, ay - by), (cx - bx, cy - by)
        lu, lv = math.hypot(*u), math.hypot(*v)
        if lu == 0 or lv == 0 or abs((u[0] * v[0] + u[1] * v[1]) / (lu * lv)) > RECT_ANGLE_TOL:
            return None
    return clean


class _Collector:
    def __init__(self, drawing: Drawing):
        self.d = drawing
        self.counter = 0
        self.truncated = False

    def seg(self, a, b) -> None:
        if len(self.d.segments) >= MAX_SEGMENTS:
            self.truncated = True
            return
        s = self.d.scale
        self.d.segments.append((a[0] * s, a[1] * s, b[0] * s, b[1] * s))

    def polyline(self, pts, closed: bool) -> None:
        for a, b in zip(pts, pts[1:]):
            self.seg(a, b)
        if closed and len(pts) > 2:
            self.seg(pts[-1], pts[0])

    def add(self, e: DXFGraphic, layer: str, handle: str, depth: int) -> None:
        kind = e.dxftype()
        s = self.d.scale
        if kind == "INSERT":
            if depth >= MAX_DEPTH:
                return
            try:
                subs = list(e.virtual_entities())
            except Exception:  # noqa: BLE001 — بلوك تالف: نكمل باقي الرسمة
                self.d.warnings.append(f"بلوك اتعذر فكه: {e.dxf.get('name', '?')}")
                return
            for i, sub in enumerate(subs):
                sub_layer = sub.dxf.get("layer", "0")
                self.add(sub, layer if sub_layer == "0" else sub_layer, f"{handle}.{i}", depth + 1)
            return
        if kind == "LINE":
            self.seg((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y))
        elif kind in ("LWPOLYLINE", "POLYLINE"):
            if kind == "LWPOLYLINE":
                pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
                has_bulge = any(abs(b) > 1e-9 for *_, b in e.get_points("xyb"))
                closed = bool(e.closed)
            else:
                if e.is_3d_polyline or e.is_poly_face_mesh or e.is_polygon_mesh:
                    return
                pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in e.vertices]
                has_bulge = any(abs(v.dxf.get("bulge", 0)) > 1e-9 for v in e.vertices)
                closed = bool(e.is_closed)
            self.polyline(pts, closed)
            first_last = len(pts) > 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-9
            if (closed or first_last) and not has_bulge:
                rect = _rectangle(pts)
                if rect:
                    scaled = [(x * s, y * s) for x, y in rect]
                    r = Rect(handle, layer, scaled)
                    if MIN_SIDE <= r.short and r.long <= MAX_SIDE:
                        self.d.rects.append(r)
        elif kind in ("CIRCLE", "ARC"):
            c, rad = e.dxf.center, e.dxf.radius
            a0, a1 = (0.0, 360.0) if kind == "CIRCLE" else (e.dxf.start_angle, e.dxf.end_angle)
            if a1 < a0:
                a1 += 360
            n = max(8, int((a1 - a0) / 15))
            pts = [(c.x + rad * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
                    c.y + rad * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
            self.polyline(pts, False)
        elif kind in ("TEXT", "MTEXT", "ATTRIB"):
            if kind == "MTEXT":
                text, p, h = e.plain_text(), e.dxf.insert, e.dxf.get("char_height", 0)
            else:
                text, p, h = e.dxf.text, text_point(e), e.dxf.get("height", 0)
            text = (text or "").strip()
            if text:
                self.d.texts.append(Text(text, p.x * s, p.y * s, layer, h * s))


def text_point(e):
    """مكان الكتابة الحقيقي: TEXT المتوسّطة أو اليمين بيتحدد مكانها بـ align_point مش insert."""
    if e.dxftype() in ("TEXT", "ATTRIB") and (e.dxf.get("halign", 0) or e.dxf.get("valign", 0)) \
            and e.dxf.hasattr("align_point"):
        return e.dxf.align_point
    return e.dxf.insert


def read_dxf(path: str, units: str | None = None) -> Drawing:
    """units: mm / cm / m / in / ft. لو None بتتاخد من الملف، ولو الملف مش محددها: mm."""
    try:
        doc = ezdxf.readfile(path)
    except IOError as e:
        raise ValueError(f"الملف مش موجود أو مش بيتقري: {path}") from e
    except ezdxf.DXFStructureError as e:
        raise ValueError(f"ملف DXF تالف أو مش DXF: {e}") from e
    warnings = []
    file_units = detect_units(doc)
    if units is None:
        units = file_units or "mm"
        if file_units is None:
            warnings.append("وحدة الرسمة مش متحددة في الملف؛ اتفرض إنها مليمتر. غيّرها لو غلط.")
    if units not in UNIT_SCALES:
        raise ValueError(f"وحدة غير معروفة: {units}. المتاح: {', '.join(UNIT_SCALES)}")
    d = Drawing(path, units, UNIT_SCALES[units], warnings=warnings)
    d.layers = sorted(layer.dxf.name for layer in doc.layers)
    col = _Collector(d)
    for e in doc.modelspace():
        col.add(e, e.dxf.get("layer", "0"), e.dxf.handle, 0)
    if col.truncated:
        d.warnings.append(f"الرسمة كبيرة: اتعرض أول {MAX_SEGMENTS:,} خط بس (الحصر مش متأثر).")
    return d
