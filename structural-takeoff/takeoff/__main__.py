"""سطر الأوامر:

    python -m takeoff examples/villa.json -o villa.xlsx
    python -m takeoff examples/villa.json -o villa.xlsx --save villa.takeoff
    python -m takeoff --load villa.takeoff -o villa.xlsx
"""
from __future__ import annotations

import argparse
import json
import sys

from .excel import export_excel
from .project import run
from .storage import load_project, save_project


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="takeoff", description="حصر الأعمال الإنشائية")
    ap.add_argument("input", nargs="?", help="ملف المشروع JSON")
    ap.add_argument("-o", "--output", help="ملف Excel الناتج")
    ap.add_argument("--save", help="احفظ المشروع في ملف SQLite")
    ap.add_argument("--load", help="افتح المشروع من ملف SQLite")
    args = ap.parse_args(argv)

    try:
        if args.load:
            project = load_project(args.load)
        elif args.input:
            with open(args.input, encoding="utf-8") as f:
                project = json.load(f)
        else:
            ap.error("حدد ملف المشروع أو --load")
        res = run(project)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(f"خطأ: {e}", file=sys.stderr)
        return 1

    print(f"المشروع: {project.get('name', '')} — {res.rules.name}")
    print(f"  {'البند':<40} {'صافي':>12} {'بالهالك':>12}")
    for line in res.boq():
        fmt = {"ton": ".3f", "No.": ".0f"}.get(line.unit, ".2f")
        print(f"  {line.item:<40} {line.net:>12{fmt}} {line.gross:>12{fmt}} {line.unit}")
    print("  الحديد حسب القطر (صافي):")
    for dia, d in res.steel_by_dia().items():
        print(f"    Ø{dia:<4g} {d['weight']:>10.1f} kg")
    print(f"  إجمالي الحديد (صافي): {res.steel_total / 1000:.3f} ton")
    n_unv = sum(1 for r in res.rules.used.values() if not r.verified)
    if n_unv:
        print(f"  ⚠️ عدد قيم الكود اللي محتاجة مراجعة على الأصل: {n_unv} (التفاصيل في Excel، شيت الفروض والمراجع).")

    if args.output:
        export_excel(res, args.output)
        print(f"اتحفظ: {args.output}")
    if args.save:
        v = save_project(args.save, project)
        print(f"اتحفظ المشروع: {args.save} (نسخة {v})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
