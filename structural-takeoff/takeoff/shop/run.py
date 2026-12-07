"""تشغيل لوحة تسليح البلاطة من لوحات المكتب (مشترك بين سطر الأوامر والواجهة)."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from ..checks import Check, check_slab_mesh, dxf_lines
from ..codes import CodeRules
from ..dxf.office import read_office_set
from ..rebar import BarItem
from .bbs_excel import export_bbs
from .draw import write_slab_sheet
from .rft_sheet import is_rft_sheet, read_rft_sheet, rft_bbs
from .slab import ROUND_UP, mesh_shop, parse_mesh


@dataclass
class ShopResult:
    name: str
    items: list[BarItem]
    checks: list[Check]
    code_name: str
    pt: bool
    thickness: float | None
    warnings: list[str] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)      # ملاحظات مراجعة لوحة الحديد الإضافي
    extra_count: int = 0                                     # سطور الحديد الإضافي في الـ BBS

    def weight_by_dia(self) -> dict[float, float]:
        out: dict[float, float] = defaultdict(float)
        for it in self.items:
            out[it.dia] += it.weight
        return dict(sorted(out.items()))

    @property
    def pieces(self) -> int:
        return sum(it.total_bars for it in self.items)


def slab_shop(files: list[str], out_dxf: str, bbs_xlsx: str | None = None, mesh: str | None = None,
              cover: float = 25, lap: float = 0.5, stock: float = 12.0, step: float = ROUND_UP,
              layers: str = "BT", units: str | None = None, code: str | None = None, fc: float = 35,
              fy: float | None = None, pt: bool = False) -> ShopResult:
    rft_files = [f for f in files if is_rft_sheet(f)]
    rfts = [read_rft_sheet(f, units) for f in rft_files]
    if mesh is None:        # من ملاحظات لوحة الحديد الإضافي، وإلا الافتراضي
        sheet_mesh = next((r.mesh for r in rfts if r.mesh), None)
        mesh = f"T{sheet_mesh[0]:g}@{sheet_mesh[1]:g}" if sheet_mesh else "T10@300"
    m = parse_mesh(mesh)
    if not m:
        raise ValueError(f"صيغة الشبكة غلط: {mesh} (المفروض زي T10@300)")
    plan_files = [f for f in files if f not in rft_files]
    if not plan_files:
        raise ValueError("محتاج لوحة الأبعاد (S-SLAB-EDGE) مع لوحة الحديد الإضافي")
    o = read_office_set(plan_files, units=units)
    if not o.outline:
        raise ValueError("مفيش حد بلاطة (S-SLAB-EDGE) مقفول في اللوحات دي")
    name = f"SLAB {o.slab_name}" if o.slab_name else "SLAB"
    dia, sp = m
    groups, items = mesh_shop(o.outline, o.opening_loops, dia, sp, cover, lap, stock,
                              f"بلاطة {o.slab_name or ''}".strip(), layers, step)
    where = {"BT": "TOP & BOTTOM", "B": "BOTTOM", "T": "TOP"}[layers]
    element = f"بلاطة {o.slab_name or ''}".strip()
    extra = [it for r in rfts for it in rft_bbs(r, element, stock, lap)]
    items = items + extra
    notes = [f"MESH T{dia:g}@{sp:g} EACH WAY {where}",
             f"COVER {cover:g} mm AT SLAB EDGES AND OPENINGS",
             f"LAP LENGTH {lap * 1000:.0f} mm - STOCK BAR {stock:g} m - STAGGER LAPS",
             ("ADDITIONAL BARS FROM " + ", ".join(r.name for r in rfts) + " (MARKS A/E/BB); OPENING & ANCHOR-ZONE "
              "BARS NOT INCLUDED") if rfts else "ADDITIONAL BARS (TOP OVER COLUMNS / AROUND OPENINGS) NOT INCLUDED"]
    pt = pt or bool(o.tendons or o.system)
    code = code or ("ACI" if pt else "ECP")
    rules = CodeRules(code, fc, fy or (420 if code == "ACI" else 400))
    checks = check_slab_mesh(rules, o.thickness, dia, sp, cover, lap, pt, layers)
    notes += [""] + dxf_lines(checks, rules.name)
    write_slab_sheet(out_dxf, o.outline, o.opening_loops, groups, items, name, notes)
    if bbs_xlsx:
        export_bbs(items, bbs_xlsx, name, notes, checks, [f for r in rfts for f in r.findings])
    warnings = list(o.warnings)
    if o.thickness is None:
        warnings.insert(0, "سمك البلاطة مش مكتوب في اللوحة؛ شرط أقل تسليح ما اتراجعش.")
    return ShopResult(name, items, checks, rules.name, pt, o.thickness, warnings,
                      [f for r in rfts for f in r.findings], len(extra))


def summary_lines(r: ShopResult) -> list[str]:
    out = [f"{r.name}: {len(r.items)} رقم سيخ، {r.pieces} قطعة"
           + (f" (منهم {r.extra_count} رقم حديد إضافي)" if r.extra_count else "")]
    out += [f"  T{d:g}: {w:.0f} كجم" for d, w in r.weight_by_dia().items()]
    out.append(f"مراجعة التفاصيل ({r.code_name}{'، بلاطة بوست تنشن' if r.pt else ''}):")
    out += [f"  {'✓' if c.ok else '✗'} {c.item}: مطلوب {c.required}، موجود {c.provided} — {c.status}"
            for c in r.checks]
    if r.findings:
        out.append(f"مراجعة لوحة الحديد الإضافي ({len(r.findings)} ملاحظة):")
        out += [f"  • {f}" for f in r.findings]
    out += [f"تنبيه: {w}" for w in r.warnings]
    return out
