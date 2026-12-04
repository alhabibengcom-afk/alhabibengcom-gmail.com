"""المشروع: الإعدادات + قائمة العناصر، وتجميع جدول الكميات والحديد."""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field

from .codes import CodeRules
from .elements import DEFAULT_COVERS, ELEMENT_TYPES, ElementResult, Settings, calculate
from .rebar import BarItem, unit_weight


# ترتيب بنود جدول الكميات، ونوع الهالك لكل بند
QTY_ORDER = ("pc", "rc", "form_pc", "form", "rebar", "strand", "anchor_live", "anchor_dead", "wedges", "pockets",
             "duct", "couplers", "grout", "chairs",
             "blocks")
QTY_WASTE = {"pc": "concrete", "rc": "concrete", "form_pc": "formwork", "form": "formwork", "strand": "steel"}


@dataclass
class BoqLine:
    item: str
    unit: str
    net: float
    waste_pct: float

    @property
    def gross(self) -> float:
        return self.net * (1 + self.waste_pct / 100.0)


@dataclass
class TakeoffResult:
    project: dict
    rules: CodeRules
    elements: list[ElementResult] = field(default_factory=list)

    @property
    def bars(self) -> list[BarItem]:
        return [b for e in self.elements for b in e.bars]

    def steel_by_dia(self) -> "OrderedDict[float, dict]":
        """إجمالي الأطوال والأوزان لكل قطر."""
        out: dict[float, dict] = {}
        for b in self.bars:
            d = out.setdefault(b.dia, {"length": 0.0, "weight": 0.0})
            d["length"] += b.total_length
            d["weight"] += b.weight
        return OrderedDict(sorted(out.items()))

    def steel_by_kind(self) -> "OrderedDict[str, float]":
        out: dict[str, float] = OrderedDict((k, 0.0) for k in ELEMENT_TYPES)
        for e in self.elements:
            out[e.kind] += sum(b.weight for b in e.bars)
        return OrderedDict((k, v) for k, v in out.items() if v > 0)

    @property
    def steel_total(self) -> float:
        return sum(b.weight for b in self.bars)

    def boq(self) -> list[BoqLine]:
        """جدول الكميات مجمّع حسب البند، بترتيب ثابت للأنواع."""
        w = self.project.get("waste", {}) or {}
        waste = {"concrete": float(w.get("concrete", 0)), "formwork": float(w.get("formwork", 0)),
                 "steel": float(w.get("steel", 0))}
        lines: "OrderedDict[tuple[str, str], list]" = OrderedDict()
        keys = list(QTY_ORDER) + sorted({q.key for e in self.elements for q in e.quantities} - set(QTY_ORDER))
        for key in keys:
            if key == "rebar":
                for kind, kg in self.steel_by_kind().items():
                    lines[(f"حديد تسليح {ELEMENT_TYPES[kind]}", "ton")] = [kg / 1000.0, waste["steel"]]
                continue
            pct = waste.get(QTY_WASTE.get(key, ""), 0.0)
            for e in self.elements:
                for q in e.quantities:
                    if q.key == key:
                        lines.setdefault((q.description, q.unit), [0.0, pct])[0] += q.value
        return [BoqLine(item, unit, v[0], v[1]) for (item, unit), v in lines.items()]


def build_settings(project: dict) -> Settings:
    code = str(project.get("code", "ECP")).upper()
    fc = project.get("concrete_strength", 25 if code == "ECP" else 28)
    lap = project.get("lap_override")
    rules = CodeRules(code, float(fc), float(project.get("fy", 400 if code == "ECP" else 420)),
                      float(lap) if lap else None)
    covers = dict(DEFAULT_COVERS)
    covers.update({k: float(v) for k, v in (project.get("covers") or {}).items()})
    stock = float(project.get("stock_length", 12.0))
    if stock <= 0:
        raise ValueError("طول السيخ التجاري لازم يكون أكبر من صفر")
    return Settings(rules, stock, covers)


def run(project: dict) -> TakeoffResult:
    settings = build_settings(project)
    elements = project.get("elements") or []
    if not elements:
        raise ValueError("المشروع مفيهوش عناصر")
    names = [e.get("name") for e in elements]
    dup = {x for x in names if x and names.count(x) > 1}
    if dup:
        raise ValueError(f"أسماء عناصر متكررة: {', '.join(sorted(dup))}")
    res = TakeoffResult(project, settings.rules)
    for spec in elements:
        res.elements.append(calculate(spec, settings))
    return res


__all__ = ["run", "TakeoffResult", "BoqLine", "build_settings", "unit_weight"]
