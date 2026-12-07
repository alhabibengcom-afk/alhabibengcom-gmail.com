"""قراءة لوحات المكتب الإنشائية (بلاطات البوست تنشن) من DXF.

مواصفات الرسم المعتمدة (زي لوحات S-MA1):
- لوحة أبعاد الخرسانة: حد البلاطة خطوط على S-SLAB-EDGE، والفتحات على S-OPENING (بالـ X)،
  والدروب على S-DROP، والأعمدة تهشير SOLID على S-COLS-FILL (أو 4 خطوط على S-COLS)،
  والكمرات خطين متوازيين على S-BEAM، والكتابات على S-TAG (SLAB t=220، DROP t=450، B1 (250x700)).
- لوحات الكابلات: الكابل خط متصل على S-TENDON-*، والشرطة الصغيرة عليه = كرسي،
  الطرف الحي: سهم ثم دايرة على S-STR-BUB فيها عدد الأسلاك (3S)، والطرف الميت شرطتين على S-DEAD،
  ورقم الكابل على S-TID-TAG.

الناتج عناصر مشروع (بلاطة بوست تنشن + أعمدة + كمرات) بالأبعاد من الرسمة،
والارتفاعات والتسليح افتراضية لازم تتراجع.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import ezdxf

from ..gui.schema import new_element, unique_name
from .reader import INSUNITS, UNIT_SCALES, text_point

Pt = tuple[float, float]
Seg = tuple[Pt, Pt]

TICK_MAX = 1.0           # م: أي جزء متصل على layer الكابل أقصر من كده = شرطة كرسي
BUBBLE_PERP = 0.15       # م: بعد دايرة الأسلاك عن امتداد الكابل
TAG_PERP = 0.40          # م: بعد رقم الكابل عن امتداد الكابل
BEAM_GAP = (0.10, 1.20)  # م: المسافة بين خطين الكمرة
CHAIR_SPACING = 1.0      # م: قاعدة المكتب وتفصيلة D5 (n@1.00)
STRESSING_TAIL = 0.6     # م: ذيل الشد لكل سلك لكل طرف حي (قاعدة المكتب)
SLAB_NAME_RE = re.compile(r"\bslab\s+([A-Z0-9]+(?:-[A-Z0-9]+)+)", re.I)   # Slab M-A-1


@dataclass
class Tendon:
    id: str
    length: float
    strands: int
    live_ends: int
    sheet: str
    layer: str


@dataclass
class OfficeSet:
    units: str = "m"
    sheets: list[str] = field(default_factory=list)
    slab_name: str = ""
    slab_area: float = 0.0
    slab_perimeter: float = 0.0
    slab_bbox: tuple[float, float] = (0.0, 0.0)
    outline: list[Pt] = field(default_factory=list)                         # رؤوس حد البلاطة بالترتيب
    opening_loops: list[list[Pt]] = field(default_factory=list)
    openings: list[tuple[float, float]] = field(default_factory=list)       # (مساحة، محيط)
    thickness: float = 0.0
    drops: list[dict] = field(default_factory=list)
    columns: Counter = field(default_factory=Counter)                       # (قصير، طويل) → عدد
    beams: list[dict] = field(default_factory=list)
    beam_schedule: dict[str, dict] = field(default_factory=dict)   # من لوحة قطاعات الكمرات (S-DET-TXT)
    wall_lines: float = 0.0
    tendons: list[Tendon] = field(default_factory=list)
    drawn_chairs: int = 0
    chair_texts: int = 0
    dead_bars: int = 0
    system: str = ""
    strand: str = ""
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- هندسة
def _key(p) -> Pt:
    return (round(p[0], 4), round(p[1], 4))


def _components(segs: list[Seg]) -> list[list[Seg]]:
    parent: dict[Pt, Pt] = {}

    def find(a: Pt) -> Pt:
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in segs:
        parent[find(a)] = find(b)
    groups: dict[Pt, list[Seg]] = defaultdict(list)
    for s in segs:
        groups[find(s[0])].append(s)
    return list(groups.values())


def _length(segs) -> float:
    return sum(math.dist(a, b) for a, b in segs)


def _degrees(segs) -> Counter:
    return Counter(p for s in segs for p in s)


def _loop(segs: list[Seg]) -> list[Pt] | None:
    """الرؤوس بالترتيب لو الخطوط بتعمل شكل مقفول بسيط."""
    deg = _degrees(segs)
    if not segs or any(k != 2 for k in deg.values()):
        return None
    adj: dict[Pt, list[Pt]] = defaultdict(list)
    for a, b in segs:
        adj[a].append(b)
        adj[b].append(a)
    start = segs[0][0]
    order, prev, cur = [start], None, start
    while True:
        nxt = adj[cur][0] if adj[cur][0] != prev else adj[cur][1]
        if nxt == start:
            break
        order.append(nxt)
        prev, cur = cur, nxt
        if len(order) > len(deg):
            return None
    return order if len(order) == len(deg) else None


def _area(poly: list[Pt]) -> float:
    return 0.5 * abs(sum(poly[i][0] * poly[i - 1][1] - poly[i - 1][0] * poly[i][1] for i in range(len(poly))))


def _perimeter(poly: list[Pt]) -> float:
    return sum(math.dist(poly[i], poly[i - 1]) for i in range(len(poly)))


def _hull(pts: list[Pt]) -> list[Pt]:
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[Pt] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[Pt] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _quad_sides(pts: list[Pt]) -> tuple[float, float]:
    """ضلعين مستطيل (حتى لو مايل) من 4 رؤوس بأي ترتيب."""
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    p = sorted(pts, key=lambda q: math.atan2(q[1] - cy, q[0] - cx))
    a, b = math.dist(p[0], p[1]), math.dist(p[1], p[2])
    return (min(a, b), max(a, b))


def _bbox(pts) -> tuple[float, float, float, float]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _shape(segs: list[Seg]) -> tuple[float, float, list[Pt]]:
    """مساحة ومحيط شكل مقفول؛ ولو فيه خطوط زيادة (X الفتحات) ناخد الغلاف الخارجي."""
    loop = _loop(segs)
    if loop is None:
        loop = _hull(list(_degrees(segs)))
    return _area(loop), _perimeter(loop), loop


# ---------------------------------------------------------------- قراءة اللوحة
class _Sheet:
    def __init__(self, path: str, units: str | None, warnings: list[str]):
        self.name = os.path.basename(path)
        self.doc = ezdxf.readfile(path)
        self.msp = self.doc.modelspace()
        u = units or INSUNITS.get(int(self.doc.header.get("$INSUNITS", 0)))
        if not u:
            # الوحدة مش مكتوبة: لو الرسمة كلها أصغر من 1000 وحدة يبقى بالمتر
            xs = [c for e in self.msp.query("LINE") for c in (e.dxf.start.x, e.dxf.end.x)]
            span = (max(xs) - min(xs)) if xs else 0
            u = "m" if 0 < span < 1000 else "mm"
            warnings.append(f"{self.name}: وحدة الرسمة مش متحددة؛ اتفرض إنها {u}. غيّرها لو غلط.")
        self.units = u
        self.k = UNIT_SCALES[u]

    def pt(self, v) -> Pt:
        return _key((v.x * self.k, v.y * self.k))

    def lines(self, layer: str) -> list[Seg]:
        out = []
        for e in self.msp.query("LINE LWPOLYLINE"):
            if e.dxf.layer.upper() != layer:
                continue
            if e.dxftype() == "LINE":
                out.append((self.pt(e.dxf.start), self.pt(e.dxf.end)))
            else:
                pts = [self.pt(ezdxf.math.Vec3(p[0], p[1])) for p in e.get_points("xy")]
                if e.closed:
                    pts.append(pts[0])
                out += list(zip(pts, pts[1:]))
        return [s for s in out if s[0] != s[1]]

    def texts(self, layer: str | None = None) -> list[tuple[str, Pt]]:
        out = []
        for e in self.msp.query("TEXT MTEXT"):
            if layer and e.dxf.layer.upper() != layer:
                continue
            txt = e.dxf.text if e.dxftype() == "TEXT" else e.plain_text()
            out.append((txt.strip(), self.pt(text_point(e))))
        return out

    def layers(self) -> set[str]:
        return {e.dxf.layer.upper() for e in self.msp}


def _nearest(texts, p: Pt, max_d: float):
    best = None
    for t, q in texts:
        d = math.dist(p, q)
        if d <= max_d and (best is None or d < best[0]):
            best = (d, t)
    return best[1] if best else None


def _read_concrete(sh: _Sheet, out: OfficeSet) -> None:
    tags = sh.texts("S-TAG") + sh.texts("S-THK-TAG")
    notes = " ".join(t for t, _ in sh.texts())

    # البلاطة
    comps = _components(sh.lines("S-SLAB-EDGE"))
    if comps:
        comps.sort(key=lambda c: _length(c), reverse=True)
        area, perim, loop = _shape(comps[0])
        if _loop(comps[0]) is None:
            out.warnings.append(f"{sh.name}: حد البلاطة مش مقفول؛ اتاخد الغلاف الخارجي.")
        x0, y0, x1, y1 = _bbox(loop)
        out.slab_area, out.slab_perimeter, out.slab_bbox = area, perim, (x1 - x0, y1 - y0)
        out.outline = loop
        for extra in comps[1:]:
            if _length(extra) > 1:
                out.warnings.append(f"{sh.name}: فيه خطوط حد بلاطة تانية ({_length(extra):.1f} م) ما اتحسبتش.")
    m = SLAB_NAME_RE.search(notes)
    out.slab_name = m.group(1) if m else out.slab_name

    ts = [int(m.group(1)) for t, _ in tags for m in [re.search(r"SLAB\s*t\s*=\s*(\d+)", t, re.I)] if m]
    if not ts:
        ts = [int(m.group(1)) for m in [re.search(r"\bt\s*=\s*(\d+)\s*mm", notes, re.I)] if m]
    if ts:
        out.thickness = Counter(ts).most_common(1)[0][0] / 1000.0
    else:
        out.warnings.append(f"{sh.name}: سمك البلاطة مش مكتوب؛ دخّله يدوي.")

    # الفتحات
    for c in _components(sh.lines("S-OPENING")):
        a, p, loop = _shape(c)
        if a > 0.01:
            out.openings.append((a, p))
            out.opening_loops.append(loop)

    # الدروب
    thk = [((int(re.search(r"(\d+)", t).group(1)) / 1000.0), q) for t, q in tags
           if re.search(r"DROP\s*t\s*=\s*\d+|^\d+\s*THK", t, re.I)]
    for c in _components(sh.lines("S-DROP")):
        a, p, loop = _shape(c)
        if a < 0.05:
            continue
        x0, y0, x1, y1 = _bbox(loop)
        centre = ((x0 + x1) / 2, (y0 + y1) / 2)
        inside = [t for t, q in thk if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and t > out.thickness]
        cand = inside or [t for t, q in sorted(thk, key=lambda tq: math.dist(tq[1], centre))
                          if math.dist(q, centre) < 6 and t > out.thickness][:1]
        if not cand:
            out.warnings.append(f"{sh.name}: دروب عند ({centre[0]:.1f}, {centre[1]:.1f}) من غير سمك؛ اتساب.")
            continue
        out.drops.append({"area": round(a, 3), "perimeter": round(p, 3), "thickness": max(cand)})

    # الأعمدة: التهشير SOLID، ولو مفيش نستخدم المستطيلات
    found = 0
    for e in sh.msp.query("SOLID TRACE"):
        if "COL" not in e.dxf.layer.upper():
            continue
        pts = list({sh.pt(v) for v in (e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx2, e.dxf.vtx3)})
        if len(pts) == 4:
            a, b = _quad_sides(pts)
            out.columns[(round(a, 2), round(b, 2))] += 1
            found += 1
    if not found:
        for c in _components(sh.lines("S-COLS")):
            loop = _loop(c)
            if loop and len(loop) == 4:
                a, b = _quad_sides(loop)
                out.columns[(round(a, 2), round(b, 2))] += 1

    # الكمرات: خطين متوازيين
    beam_tags = []
    for t, q in tags:
        m = re.search(r"^(B\d+[A-Z]?)\s*\(\s*(\d+)\s*[xX×*]\s*(\d+)\s*\)", t)
        if m:
            beam_tags.append(((m.group(1), int(m.group(2)) / 1000.0, int(m.group(3)) / 1000.0), q))
    segs = [s for c in _components(sh.lines("S-BEAM")) for s in [_merge_straight(c)] if s]
    used = set()
    for i, s1 in enumerate(segs):
        if i in used:
            continue
        best = None
        for j in range(i + 1, len(segs)):
            if j in used:
                continue
            gap = _parallel_gap(s1, segs[j])
            if gap and BEAM_GAP[0] <= gap <= BEAM_GAP[1] and (best is None or gap < best[0]):
                best = (gap, j)
        if not best:
            continue
        used |= {i, best[1]}
        s2 = segs[best[1]]
        length = max(math.dist(*s1), math.dist(*s2))
        mid = tuple((s1[0][k] + s1[1][k] + s2[0][k] + s2[1][k]) / 4 for k in (0, 1))
        tag = _nearest([(bt, q) for bt, q in beam_tags], mid, 12.0)
        beam = {"length": round(length, 3), "b": round(best[0], 3)}
        if tag:
            beam["name"], beam["b"], beam["h"] = tag[0], tag[1], tag[2]
        out.beams.append(beam)

    out.wall_lines += _length(sh.lines("S-WALL"))


def _merge_straight(c: list[Seg]) -> Seg | None:
    """جزء متصل على خط واحد مستقيم → خط واحد."""
    deg = _degrees(c)
    ends = [p for p, k in deg.items() if k == 1]
    if len(ends) != 2:
        return None
    if abs(_length(c) - math.dist(*ends)) > 0.01:
        return None
    return (ends[0], ends[1])


def _parallel_gap(s1: Seg, s2: Seg) -> float | None:
    d1 = (s1[1][0] - s1[0][0], s1[1][1] - s1[0][1])
    d2 = (s2[1][0] - s2[0][0], s2[1][1] - s2[0][1])
    l1, l2 = math.hypot(*d1), math.hypot(*d2)
    if not l1 or not l2:
        return None
    u = (d1[0] / l1, d1[1] / l1)
    if abs(u[0] * d2[1] / l2 - u[1] * d2[0] / l2) > 0.02:          # مش متوازيين
        return None
    v = (s2[0][0] - s1[0][0], s2[0][1] - s1[0][1])
    gap = abs(u[0] * v[1] - u[1] * v[0])
    # لازم يكون فيه تداخل في الطول
    t = sorted(u[0] * (p[0] - s1[0][0]) + u[1] * (p[1] - s1[0][1]) for p in s2)
    if t[1] < 0.5 or t[0] > l1 - 0.5:
        return None
    return gap


def _ends(c: list[Seg]) -> list[tuple[Pt, tuple[float, float]]]:
    """أطراف الكابل واتجاه الخروج من كل طرف."""
    deg = _degrees(c)
    ends = [p for p, k in deg.items() if k == 1]
    out = []
    for p in ends:
        s = next(s for s in c if p in s)
        q = s[0] if s[1] == p else s[1]
        L = math.dist(p, q)
        out.append((p, ((p[0] - q[0]) / L, (p[1] - q[1]) / L)))
    return out


def _on_extension(end, q: Pt, max_perp: float) -> float | None:
    (p, u) = end
    v = (q[0] - p[0], q[1] - p[1])
    along = u[0] * v[0] + u[1] * v[1]
    perp = abs(u[0] * v[1] - u[1] * v[0])
    return along if along > -0.05 and perp <= max_perp else None


def _read_tendons(sh: _Sheet, out: OfficeSet, seen: set) -> None:
    layers = sorted(L for L in sh.layers() if "TENDON" in L and "TAG" not in L)
    bubbles = []
    texts_b = sh.texts("S-STR-BUB")
    for e in sh.msp.query("CIRCLE"):
        if "STR-BUB" not in e.dxf.layer.upper():
            continue
        c = sh.pt(e.dxf.center)
        t = _nearest(texts_b, c, e.dxf.radius * sh.k * 2.5)
        m = re.search(r"(\d+)", t or "")
        bubbles.append((c, int(m.group(1)) if m else None))
    tids = [(t, q) for t, q in sh.texts("S-TID-TAG") if t]

    notes = " ".join(t for t, _ in sh.texts("S-SHEET-TEXT"))
    if re.search(r"\bunbonded\b", notes, re.I):
        out.system = out.system or "unbonded"
    elif re.search(r"\bbonded\b", notes, re.I):
        out.system = out.system or "bonded"
    m = re.search(r"strands?\s*(12\.7|15\.2)", notes, re.I)
    if m:
        out.strand = out.strand or m.group(1)
    if not out.slab_name:
        m = SLAB_NAME_RE.search(notes)
        out.slab_name = m.group(1) if m else ""

    # الكابلات من كل الـ layers الأول، وبعدين كل دايرة وكل رقم يتربطوا بأقرب طرف هما على امتداده
    raw = []                                   # [layer, length, ends]
    for layer in layers:
        for c in _components(sh.lines(layer)):
            length = _length(c)
            if length < TICK_MAX:
                out.drawn_chairs += 1
                continue
            ends = _ends(c)
            if len(ends) != 2:
                out.warnings.append(f"{sh.name}: كابل على {layer} طوله {length:.1f} م شكله متفرع؛ اتحسب بطوله.")
            raw.append([layer, length, ends])

    def best_end(q: Pt, max_perp: float):
        best = None
        for i, (_l, _len, ends) in enumerate(raw):
            for end in ends:
                a = _on_extension(end, q, max_perp)
                if a is not None and (best is None or a < best[0]):
                    best = (a, i)
        return best

    strands: dict[int, list[int]] = defaultdict(list)
    live: Counter = Counter()
    lost = 0
    for bc, ns in bubbles:
        hit = best_end(bc, BUBBLE_PERP)
        if hit is None:
            lost += 1
            continue
        live[hit[1]] += 1
        if ns:
            strands[hit[1]].append(ns)
    ids: dict[int, tuple[float, str]] = {}
    for t, q in tids:
        hit = best_end(q, TAG_PERP)
        if hit and (hit[1] not in ids or hit[0] < ids[hit[1]][0]):
            ids[hit[1]] = (hit[0], t)

    for i, (layer, length, _e) in enumerate(raw):
        tid = ids[i][1] if i in ids else f"{layer.replace('S-TENDON-', '')}-?{i + 1:02d}"
        if (tid, round(length, 1)) in seen:
            out.warnings.append(f"{sh.name}: الكابل {tid} متكرر في لوحة تانية؛ اتحسب مرة واحدة.")
            continue
        seen.add((tid, round(length, 1)))
        le = live[i]
        if not le:
            out.warnings.append(f"{sh.name}: الكابل {tid} ملقيتلوش طرف حي (دايرة الأسلاك)؛ اتفرض طرف حي واحد.")
            le = 1
        elif le > 2:
            out.warnings.append(f"{sh.name}: الكابل {tid} مربوط بيه {le} دواير أسلاك؛ اتحسب طرفين حيين.")
            le = 2
        ns = strands[i]
        if len(set(ns)) > 1:
            out.warnings.append(f"{sh.name}: الكابل {tid} عدد أسلاكه مختلف في الطرفين؛ اتاخد الأكبر.")
        out.tendons.append(Tendon(tid, round(length, 3), max(ns) if ns else 0, le, sh.name, layer))
    if lost:
        out.warnings.append(f"{sh.name}: {lost} دايرة أسلاك ما اتربطتش بكابل.")
    out.chair_texts += sum(1 for t, _ in sh.texts("S-CHAIR-TXT") if t.isdigit())
    out.dead_bars += sum(1 for e in sh.msp.query("LINE") if e.dxf.layer.upper() == "S-DEAD")


BEAM_HEAD_RE = re.compile(r"^(?P<name>[A-Z]+\d+)\s+spans?\s+(?P<spans>[\d.+\s]+?)\s*m?$", re.I)
BARS_RE = re.compile(r"(?P<pos>TOP|BOT)\s+(?P<n>\d+)\s*T\s*(?P<dia>\d{1,2})", re.I)
STIR_RE = re.compile(r"STIRRUPS?\s+T\s*(?P<dia>\d{1,2})\s*@\s*(?P<s>\d+)(?:\s*\((?P<legs>\d)\s*legs?\))?", re.I)
SKIN_RE = re.compile(r"skin\s+(?P<n>\d+)\s*T\s*(?P<dia>\d{1,2})\s*(?P<ef>e\.?f\.?)?", re.I)
SECTION_RE = re.compile(r"(\d{3})\s*[xX×*]\s*(\d{3})")


def _read_beam_schedule(sh: _Sheet, out: OfficeSet) -> None:
    """جدول الكمرات: "B1  spans 5.44 m" وتحتها TOP/BOT والكانات والـ skin في نفس العمود."""
    texts = sh.texts("S-DET-TXT")
    size = next((SECTION_RE.search(t) for t, _ in sh.texts("S-SHEET-TEXT") if SECTION_RE.search(t)), None)
    for t, p in texts:
        m = BEAM_HEAD_RE.match(t)
        if not m:
            continue
        spans = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", m.group("spans"))]
        below = " ".join(u for u, q in sorted(texts, key=lambda tq: -tq[1][1])
                         if abs(q[0] - p[0]) < 0.5 and 0 < p[1] - q[1] < 3.5)
        beam: dict = {"spans": spans}
        for b in BARS_RE.finditer(below):
            beam["top" if b.group("pos").upper() == "TOP" else "bottom"] = {"n": int(b.group("n")),
                                                                            "dia": int(b.group("dia"))}
        st = STIR_RE.search(below)
        if st:
            beam["stirrups"] = {"dia": int(st.group("dia")), "s": int(st.group("s"))}
            if st.group("legs") and st.group("legs") != "2":
                out.warnings.append(f"{m.group('name')}: كانات {st.group('legs')} فرع؛ اتحسبت فرعين بس.")
        sk = SKIN_RE.search(below)
        if sk:
            beam["skin"] = {"n": int(sk.group("n")) * (2 if sk.group("ef") else 1), "dia": int(sk.group("dia"))}
        if size:
            beam["b"], beam["h"] = int(size.group(1)) / 1000.0, int(size.group(2)) / 1000.0
        out.beam_schedule[m.group("name").upper()] = beam


def read_office_set(paths: list[str], units: str | None = None) -> OfficeSet:
    """اقرا مجموعة لوحات (أبعاد خرسانة + لوحات كابلات) لنفس البلاطة."""
    out = OfficeSet()
    hashes, seen = set(), set()
    sheets: list[tuple[bool, _Sheet]] = []
    for path in paths:
        with open(path, "rb") as f:
            h = hashlib.md5(f.read()).hexdigest()
        if h in hashes:
            out.warnings.append(f"{os.path.basename(path)}: نفس ملف تاني؛ اتساب.")
            continue
        hashes.add(h)
        sh = _Sheet(path, units, out.warnings)
        out.units = sh.units
        out.sheets.append(sh.name)
        layers = sh.layers()
        has_tendons = any("TENDON" in L and "TAG" not in L for L in layers)
        if has_tendons and "S-STR-BUB" in layers:
            _read_tendons(sh, out, seen)
        elif has_tendons:
            out.warnings.append(f"{sh.name}: كابلات من غير دواير أسلاك (لوحة تفاصيل غالباً)؛ ما اتحسبتش.")
        if "S-SLAB-EDGE" in layers:
            sheets.append((has_tendons, sh))
        if "S-DET-TXT" in layers:
            _read_beam_schedule(sh, out)
    # الخرسانة من لوحة واحدة بس (لوحات الكابلات فيها نفس الخلفية)؛ الأفضلية للوحة من غير كابلات
    if sheets:
        sheets.sort(key=lambda hs: hs[0])
        _read_concrete(sheets[0][1], out)
        if sheets[0][0]:
            out.warnings.append(f"مفيش لوحة أبعاد خرسانة منفصلة؛ الخرسانة اتقرت من {sheets[0][1].name}.")

    if out.tendons:
        common = Counter(t.strands for t in out.tendons if t.strands).most_common(1)
        for t in out.tendons:
            if not t.strands:
                t.strands = common[0][0] if common else 1
                out.warnings.append(f"الكابل {t.id}: عدد الأسلاك مش مكتوب؛ اتفرض {t.strands}.")
        dead = sum(2 - t.live_ends for t in out.tendons)
        if out.dead_bars and out.dead_bars // 2 != dead:
            out.warnings.append(f"الأطراف الميتة في الرسمة {out.dead_bars // 2} والمحسوبة {dead}؛ راجع.")
        out.warnings.append(f"الكراسي محسوبة بالقاعدة (كل {CHAIR_SPACING:g} م على طول الكابل). المرسوم: "
                            f"{out.drawn_chairs} شرطة و{out.chair_texts} رقم ارتفاع.")
        if not out.system:
            out.warnings.append("نظام الشد (مترابط/غير مترابط) مش مكتوب في الملاحظات؛ اتفرض غير مترابط.")
        if not out.strand:
            out.warnings.append("قطر السلك مش مكتوب في الملاحظات؛ اتفرض 12.7 مم.")
    if out.wall_lines:
        out.warnings.append(f"الحوائط: {out.wall_lines:.1f} م خطوط على S-WALL؛ لسه بتتدخل يدوي.")
    if not paths:
        out.warnings.append("مفيش لوحات.")
    return out


def _apply_schedule(el: dict, row: dict) -> None:
    """بيانات جدول الكمرات: الطول = مجموع البحور، والتسليح والقطاع من الجدول."""
    el["length"] = round(sum(row["spans"]), 3)
    for k in ("spans", "top", "bottom", "stirrups", "skin", "b", "h"):
        if k in row:
            el[k] = row[k]
    if "top" not in row:
        el.pop("top", None)


def office_to_elements(s: OfficeSet, existing_names: list[str]) -> tuple[list[dict], list[str]]:
    """عناصر مشروع من اللوحات: بلاطة (بوست تنشن لو فيه كابلات) + أعمدة + كمرات."""
    names = list(existing_names)
    elements: list[dict] = []
    warnings = list(s.warnings)
    src = {"dxf": s.sheets, "method": ["office"]}

    if s.slab_area or s.tendons:
        kind = "pt_slab" if s.tendons else "slab"
        el = new_element(kind, names)
        for k in ("bottom", "top", "tendons_x", "tendons_y", "anchor_zone"):
            el.pop(k, None)
        el["name"] = f"بلاطة {s.slab_name}".strip() if s.slab_name else el["name"]
        if el["name"] in names:
            el["name"] = unique_name(kind, names)
        if s.thickness:
            el["thickness"] = s.thickness
        if s.slab_area:
            open_a = sum(a for a, _ in s.openings)
            open_p = sum(p for _, p in s.openings)
            el["area"] = round(s.slab_area - open_a, 3)
            el["perimeter"] = round(s.slab_perimeter + open_p, 3)
            el["lx"], el["ly"] = (round(v, 3) for v in s.slab_bbox)
            el["edge_formwork"] = True
        else:
            warnings.append("مفيش لوحة أبعاد خرسانة (S-SLAB-EDGE)؛ مساحة البلاطة لازم تتدخل يدوي.")
        if s.drops:
            el["drops"] = s.drops
        under = sum(b["length"] * b["b"] for b in s.beams)
        if under and s.slab_area:
            el["soffit_deduct"] = round(under, 3)        # قاع الكمرات محسوب في شداتها
        if s.tendons:
            el["system"] = s.system or "unbonded"
            el["strand"] = s.strand or "12.7"
            el["tendons"] = [{"id": t.id, "length": t.length, "strands": t.strands, "live_ends": t.live_ends}
                             for t in s.tendons]
            el["chair_spacing"] = CHAIR_SPACING
            el["stressing_allowance"] = STRESSING_TAIL
        el["source"] = src
        names.append(el["name"])
        elements.append(el)

    for (a, b), cnt in sorted(s.columns.items(), key=lambda kv: -kv[1]):
        el = new_element("column", names)
        el["name"] = f"C {a * 100:.0f}×{b * 100:.0f}"
        if el["name"] in names:
            el["name"] = unique_name("column", names)
        el["b"], el["t"], el["count"] = a, b, cnt
        el["source"] = src
        names.append(el["name"])
        elements.append(el)
    if s.columns:
        warnings.append("الأعمدة: الارتفاع والتسليح افتراضيين؛ راجعهم على جدول الأعمدة.")

    if s.beam_schedule:
        # جدول الكمرات هو المرجع؛ كمرات لوحة الأبعاد بتتطابق معاه بالطول للمراجعة بس
        sup = max(s.columns, key=s.columns.get)[0] if s.columns else None
        for nm, row in s.beam_schedule.items():
            el = new_element("beam", names)
            el["name"] = nm if nm not in names else el["name"]
            if s.thickness:
                el["slab_thickness"] = s.thickness
            if sup:
                el["support_width"] = sup
            el["source"] = {"sheets": s.sheets, "from": "beam schedule"}
            _apply_schedule(el, row)
            names.append(el["name"])
            elements.append(el)
        free = dict(s.beam_schedule)
        for bm in s.beams:
            near = min(free.items(), key=lambda kv: abs(sum(kv[1]["spans"]) - bm["length"]), default=None)
            if near is None or abs(sum(near[1]["spans"]) - bm["length"]) > 0.1 * bm["length"]:
                warnings.append(f"لوحة الأبعاد: كمرة {bm.get('name') or ''} طولها {bm['length']:.2f} م ومالهاش "
                                f"مقابل في جدول الكمرات.")
                continue
            del free[near[0]]
            if bm.get("name") and bm["name"].upper() != near[0]:
                warnings.append(f"مراجعة الرسمة: الكمرة المكتوب عليها {bm['name']} في لوحة الأبعاد طولها "
                                f"{bm['length']:.2f} م، وده طول {near[0]} في جدول الكمرات؛ راجع تسمية الكمرات.")
        for nm in free:
            warnings.append(f"مراجعة الرسمة: {nm} موجودة في جدول الكمرات ومش ظاهرة في لوحة الأبعاد.")
    else:
        for bm in s.beams:
            el = new_element("beam", names)
            nm = bm.get("name")
            if nm and nm not in names:
                el["name"] = nm
            el["b"], el["length"] = bm["b"], bm["length"]
            if "h" in bm:
                el["h"] = bm["h"]
            else:
                warnings.append(f"{el['name']}: عمق الكمرة مش مكتوب؛ افتراضي.")
            if s.thickness:
                el["slab_thickness"] = s.thickness
            el["source"] = src
            names.append(el["name"])
            elements.append(el)
    if s.beams and not s.beam_schedule:
        warnings.append("الكمرات: التسليح افتراضي؛ راجعه على لوحة الكمرات.")
    elif s.beam_schedule:
        warnings.append("الكمرات: التسليح من جدول الكمرات بقواعد المكتب (علوي 0.3Ln، سفلي مستمر، كانات L/4)؛ "
                        "التثبيت الطرفي 0.5 م والثنية 0.3 م تقديري.")
    return elements, warnings
