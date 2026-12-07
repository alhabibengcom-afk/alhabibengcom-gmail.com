"""رسومات تنفيذية من لوحات المكتب:

    python -m takeoff.shop slab S-MA1-01.dxf S-MA1-08.dxf --mesh T10@300 --cover 25 --lap 0.5 -o shop.dxf --bbs bbs.xlsx
"""
from __future__ import annotations

import argparse
import sys

from ..dxf.reader import UNIT_SCALES
from .run import slab_shop, summary_lines
from .slab import ROUND_UP


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="takeoff.shop")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("slab", help="لوحة تسليح بلاطة (شبكة سفلي وعلوي) + BBS")
    s.add_argument("files", nargs="+", help="لوحة أبعاد الخرسانة (وأي لوحات تانية من نفس الدور)")
    s.add_argument("--mesh", help="القطر@المسافة لكل اتجاه، مثلاً T10@300 (الافتراضي من ملاحظات لوحة الحديد الإضافي)")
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

    try:
        r = slab_shop(args.files, args.out, args.bbs, args.mesh, args.cover, args.lap, args.stock, args.step,
                      args.layers, args.units, args.code, args.fc, args.fy, args.pt)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2 if "الشبكة" in str(e) else 1
    print("\n".join(summary_lines(r)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
