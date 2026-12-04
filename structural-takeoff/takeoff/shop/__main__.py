"""رسومات تنفيذية من لوحات المكتب:

    python -m takeoff.shop slab S-MA1-01.dxf S-MA1-08.dxf --mesh T10@300 --cover 25 --lap 0.5 -o shop.dxf --bbs bbs.xlsx
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict

from ..checks import check_slab_mesh, dxf_lines
from ..codes import CodeRules
from ..dxf.office import read_office_set
from ..dxf.reader import UNIT_SCALES
from .bbs_excel import export_bbs
from .draw import write_slab_sheet
from .slab import ROUND_UP, mesh_shop, parse_mesh


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="takeoff.shop")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("slab", help="لوحة تسليح بلاطة (شبكة سفلي وعلوي) + BBS")
    s.add_argument("files", nargs="+", help="لوحة أبعاد الخرسانة (وأي لوحات تانية من نفس الدور)")
    s.add_argument("--mesh", default="T10@300", help="القطر@المسافة لكل اتجاه، مثلاً T10@300")
    s.add_argument("--cover", type=float, default=25, help="الغطاء عند حرف البلاطة والفتحات (مم)")
    s.add_argument("--lap", type=float, default=0.5, help="طول الوصلة (م)")
    s.add_argument("--stock", type=float, default=12.0, help="طول السيخ التجاري (م)")
    s.add_argument("--step", type=float, default=ROUND_UP, help="تقريب طول قطعة القفل لأعلى (م)")
    s.add_argument("--layers", default="BT", choices=["B", "T", "BT"], help="B سفلي، T علوي")
    s.add_argument("--pt", action="store_true", help="بلاطة بوست تنشن (لو لوحات الكابلات مش مع الملفات)")
    s.add_argument("--code", choices=["ECP", "ACI"], help="الافتراضي: ACI للبوست تنشن و ECP لغيره (قاعدة المكتب)")
    s.add_argument("--fc", type=float, default=35, help="fcu للمصري أو f'c للأمريكي (N/mm²)")
    s.add_argument("--fy", type=float, help="الافتراضي 420 للأمريكي و 400 للمصري")
    s.add_argument("--units", choices=list(UNIT_SCALES))
    s.add_argument("-o", "--out", required=True, help="ملف DXF الناتج")
    s.add_argument("--bbs", help="ملف Excel لجدول التفريد")
    args = ap.parse_args(argv)

    mesh = parse_mesh(args.mesh)
    if not mesh:
        print(f"صيغة الشبكة غلط: {args.mesh} (المفروض زي T10@300)", file=sys.stderr)
        return 2
    o = read_office_set(args.files, units=args.units)
    if not o.outline:
        print("مفيش حد بلاطة (S-SLAB-EDGE) مقفول في اللوحات دي", file=sys.stderr)
        return 1
    name = f"SLAB {o.slab_name}" if o.slab_name else "SLAB"
    dia, sp = mesh
    groups, items = mesh_shop(o.outline, o.opening_loops, dia, sp, args.cover, args.lap, args.stock,
                              f"بلاطة {o.slab_name or ''}".strip(), args.layers, args.step)
    notes = [f"MESH T{dia:g}@{sp:g} EACH WAY {'TOP & BOTTOM' if args.layers == 'BT' else ('BOTTOM' if args.layers == 'B' else 'TOP')}",
             f"COVER {args.cover:g} mm AT SLAB EDGES AND OPENINGS",
             f"LAP LENGTH {args.lap * 1000:.0f} mm - STOCK BAR {args.stock:g} m - STAGGER LAPS",
             "ADDITIONAL BARS (TOP OVER COLUMNS / AROUND OPENINGS) NOT INCLUDED"]
    pt = args.pt or bool(o.tendons or o.system)
    code = args.code or ("ACI" if pt else "ECP")
    rules = CodeRules(code, args.fc, args.fy or (420 if code == "ACI" else 400))
    checks = check_slab_mesh(rules, o.thickness, dia, sp, args.cover, args.lap, pt, args.layers)
    notes += [""] + dxf_lines(checks, rules.name)
    write_slab_sheet(args.out, o.outline, o.opening_loops, groups, items, name, notes)
    if args.bbs:
        export_bbs(items, args.bbs, name, notes, checks)
    by = defaultdict(float)
    for it in items:
        by[it.dia] += it.weight
    pieces = sum(it.total_bars for it in items)
    print(f"{name}: {len(items)} رقم سيخ، {pieces} قطعة")
    for d in sorted(by):
        print(f"  T{d:g}: {by[d]:.0f} كجم")
    print(f"مراجعة التفاصيل ({rules.name}{'، بلاطة بوست تنشن' if pt else ''}):")
    for c in checks:
        print(f"  {'✓' if c.ok else '✗'} {c.item}: مطلوب {c.required}، موجود {c.provided} — {c.status}")
    if o.thickness is None:
        print("تنبيه: سمك البلاطة مش مكتوب في اللوحة؛ شرط أقل تسليح ما اتراجعش.")
    for w in o.warnings:
        print(f"تنبيه: {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
