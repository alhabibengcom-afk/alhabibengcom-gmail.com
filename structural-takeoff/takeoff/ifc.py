"""قراءة موديل IFC (Revit / Tekla / ...): أعمدة وكمرات وبلاطات وقواعد وحوائط → عناصر حصر.

الأبعاد من الجسم المبثوق (IfcExtrudedAreaSolid): القطاع مستطيل أو مضلع، والبثق هو الارتفاع أو الطول أو السمك.
العناصر المتطابقة في الأبعاد بتتجمع في عنصر واحد بعدد. التسليح والارتفاعات الإضافية بتفضل افتراضية ولازم تتراجع.

    python -m takeoff.ifc model.ifc [--to-project p.json]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass, field

KINDS = {"IfcColumn": "column", "IfcBeam": "beam", "IfcSlab": "slab", "IfcFooting": "footing",
         "IfcWall": "wall", "IfcWallStandardCase": "wall"}
ROUND = 0.01          # م: تقريب الأبعاد للتجميع (1 سم)


@dataclass
class Solid:
    depth: float                        # م
    rect: tuple[float, float] | None    # أبعاد القطاع المستطيل (م)
    poly: list[tuple[float, float]] = field(default_factory=list)   # رؤوس القطاع المضلع (م)

    @property
    def area(self) -> float:
        if self.rect:
            return self.rect[0] * self.rect[1]
        p = self.poly
        return abs(sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))) / 2

    @property
    def perimeter(self) -> float:
        if self.rect:
            return 2 * sum(self.rect)
        return sum(math.dist(self.poly[i - 1], self.poly[i]) for i in range(len(self.poly)))

    @property
    def box(self) -> tuple[float, float]:
        """(القصير، الطويل) لحدود القطاع."""
        if self.rect:
            return tuple(sorted(self.rect))
        xs, ys = [p[0] for p in self.poly], [p[1] for p in self.poly]
        return tuple(sorted((max(xs) - min(xs), max(ys) - min(ys))))


def _solids(item, scale: float) -> list[Solid]:
    if item.is_a("IfcMappedItem"):
        return [s for it in item.MappingSource.MappedRepresentation.Items for s in _solids(it, scale)]
    if item.is_a("IfcBooleanResult"):          # حائط مقصوص: الجسم الأساسي
        return _solids(item.FirstOperand, scale)
    if not item.is_a("IfcExtrudedAreaSolid"):
        return []
    prof, depth = item.SweptArea, item.Depth * scale
    if prof.is_a("IfcRectangleProfileDef"):
        return [Solid(depth, (prof.XDim * scale, prof.YDim * scale))]
    if prof.is_a("IfcArbitraryClosedProfileDef"):
        c = prof.OuterCurve
        if c.is_a("IfcIndexedPolyCurve"):
            pts = [tuple(p[:2]) for p in c.Points.CoordList]
        elif c.is_a("IfcPolyline"):
            pts = [tuple(p.Coordinates[:2]) for p in c.Points]
        else:
            return []
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        return [Solid(depth, None, [(x * scale, y * scale) for x, y in pts])] if len(pts) >= 3 else []
    return []


def _body(product, scale: float) -> list[Solid]:
    rep = product.Representation
    if not rep:
        return []
    reps = [r for r in rep.Representations if r.RepresentationIdentifier == "Body"] or list(rep.Representations)
    return [s for r in reps for it in r.Items for s in _solids(it, scale)]


@dataclass
class IfcMember:
    kind: str
    name: str
    guid: str
    dims: dict


def read_ifc(path: str) -> tuple[list[IfcMember], list[str]]:
    import ifcopenshell
    import ifcopenshell.util.unit as uu
    f = ifcopenshell.open(path)
    scale = uu.calculate_unit_scale(f)           # وحدة الطول → متر
    members, skipped = [], defaultdict(int)
    warnings: list[str] = []
    for cls in ("IfcColumn", "IfcBeam", "IfcSlab", "IfcFooting", "IfcWall"):
        for p in f.by_type(cls):                    # IfcWall بيشمل IfcWallStandardCase
            kind = KINDS[p.is_a()] if p.is_a() in KINDS else KINDS[cls]
            solids = _body(p, scale)
            if len(solids) != 1:
                skipped[kind] += 1
                continue
            s = solids[0]
            short, long_ = s.box
            if kind == "column":
                d = {"b": short, "t": long_, "height": s.depth}
            elif kind == "beam":
                d = {"b": short, "h": long_, "length": s.depth}
            elif kind == "footing":
                d = {"B": short, "L": long_, "H": s.depth}
            elif kind == "wall":
                d = {"thickness": short, "length": long_, "height": s.depth}
                if s.area < 0.95 * short * long_:
                    warnings.append(f"{p.Name or p.GlobalId}: الحائط مش مستقيم؛ اتاخد بحدوده الخارجية.")
            else:
                d = {"thickness": s.depth, "lx": long_, "ly": short}
                if not s.rect:
                    d.update(area=s.area, perimeter=s.perimeter)
            members.append(IfcMember(kind, p.Name or "", p.GlobalId, d))
    for kind, n in skipped.items():
        warnings.append(f"{n} عنصر {kind} من غير جسم مبثوق بسيط (أو أكتر من جسم)؛ ما اتقروش وضيفهم يدوي.")
    return members, warnings


def ifc_to_elements(members: list[IfcMember], existing_names: list[str]) -> tuple[list[dict], list[str]]:
    from .gui.schema import new_element
    names = list(existing_names)
    groups: dict[tuple, list[IfcMember]] = defaultdict(list)
    for m in members:
        key = (m.kind,) + tuple(sorted((k, round(v / ROUND) * ROUND) for k, v in m.dims.items()))
        if m.kind == "slab":                            # كل بلاطة عنصر لوحدها
            key += (m.guid,)
        groups[key].append(m)
    els, warnings = [], []
    prefix = {"column": "C", "beam": "B", "slab": "S", "footing": "F", "wall": "W"}
    for key, ms in sorted(groups.items(), key=lambda kv: kv[0]):
        kind, d = ms[0].kind, ms[0].dims
        el = new_element(kind, names)
        el.update({k: round(v, 3) for k, v in d.items()})
        if kind == "slab":
            el["count"] = 1
            el["name"] = ms[0].name or el["name"]
        else:
            el["count"] = len(ms)
            sizes = {"column": ("b", "t"), "beam": ("b", "h"), "footing": ("B", "L"), "wall": ("thickness", "height")}
            a, b = sizes[kind]
            el["name"] = f"{prefix[kind]} {d[a] * 100:.0f}×{d[b] * 100:.0f}"
            if kind in ("beam", "wall"):
                el["name"] += f" L{d['length']:.2f}"
            if kind == "column":
                el["name"] += f" H{d['height']:.2f}"
        while el["name"] in names:
            el["name"] += "'"
        el["source"] = {"file": "ifc", "guids": [m.guid for m in ms][:50]}
        names.append(el["name"])
        els.append(el)
    if any(m.kind == "beam" for m in members):
        warnings.append("طول الكمرة من IFC هو طول الجسم كله (شامل الركايز)؛ راجع البحر الصافي.")
    warnings.append("التسليح وسمك البلاطة للكمرات والارتفاعات الإضافية قيم افتراضية؛ راجعها لكل عنصر.")
    return els, warnings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="takeoff.ifc")
    ap.add_argument("file")
    ap.add_argument("--to-project", help="اكتب ملف مشروع JSON بالعناصر")
    a = ap.parse_args(argv)
    members, warnings = read_ifc(a.file)
    els, w2 = ifc_to_elements(members, [])
    count = defaultdict(int)
    for m in members:
        count[m.kind] += 1
    print(f"{a.file}: " + "، ".join(f"{k} {n}" for k, n in sorted(count.items())) + f" → {len(els)} عنصر")
    for e in els:
        print(f"  {e['name']} × {e.get('count', 1)}")
    for w in warnings + w2:
        print(f"تنبيه: {w}")
    if a.to_project:
        from .gui.schema import new_project
        proj = new_project()
        proj["elements"] = els
        with open(a.to_project, "w", encoding="utf-8") as f:
            json.dump(proj, f, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
