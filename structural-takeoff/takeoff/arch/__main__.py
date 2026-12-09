"""الحصر المعماري من جداول Revit المتصدرة لإكسل:

    python -m takeoff.arch summary Zone_1.xlsx Zone_2.xlsx -o arch_boq.xlsx
"""
from __future__ import annotations

import argparse
import sys

from .excel_out import export
from .schedules import KIND_NAME, read_workbook, review, summarize


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="takeoff.arch")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("summary", help="ملخص بند × دور + مراجعة")
    s.add_argument("files", nargs="+")
    s.add_argument("-o", "--out", help="ملف Excel الناتج")
    s.add_argument("--title", default="الحصر المعماري")
    a = ap.parse_args(argv)
    sheets = []
    for f in a.files:
        try:
            sheets += read_workbook(f)
        except Exception as e:   # ملف تالف أو مش xlsx
            print(f"{f}: {e}", file=sys.stderr)
            return 1
    for (kind, typ), d in sorted(summarize(sheets).items()):
        name, unit = KIND_NAME[kind]
        print(f"  {name:22} {typ[:30]:30} {sum(d.values()):12.2f} {unit}")
    for n in review(sheets):
        print(f"  ⚠️ {n}")
    if a.out:
        export(sheets, a.out, a.title)
        print(f"اتحفظ: {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
