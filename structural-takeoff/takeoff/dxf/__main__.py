"""سطر الأوامر:

    python -m takeoff.dxf scan plan.dxf [--units cm] [--map "ACOL=column"] [--to-project p.json]
    python -m takeoff.dxf template office-template.dxf [--units mm]
    python -m takeoff.dxf office S-MA1-01.dxf S-MA1-08.dxf ... [--units m] [--to-project p.json]
"""
from __future__ import annotations

import argparse
import json
import sys

from ..elements import ELEMENT_TYPES
from ..gui.schema import new_project
from .reader import UNIT_SCALES, read_dxf
from .recognize import DEFAULT_LAYER_MAP, group_candidates, groups_to_elements, recognize, summary
from .office import office_to_elements, read_office_set
from .template import write_template


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="takeoff.dxf")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="اقرا رسمة وطلّع العناصر")
    s.add_argument("file")
    s.add_argument("--units", choices=list(UNIT_SCALES))
    s.add_argument("--map", action="append", default=[], help="LAYER=column|footing|beam|slab")
    s.add_argument("--no-text", action="store_true", help="ما تستخدمش الكتابة في التعرف")
    s.add_argument("--to-project", help="اكتب ملف مشروع JSON بالعناصر")
    t = sub.add_parser("template", help="اعمل قالب DXF بالـ layers القياسية")
    t.add_argument("file")
    t.add_argument("--units", default="mm", choices=list(UNIT_SCALES))
    o = sub.add_parser("office", help="لوحات المكتب: أبعاد خرسانة + كابلات بوست تنشن")
    o.add_argument("files", nargs="+")
    o.add_argument("--units", choices=list(UNIT_SCALES))
    o.add_argument("--to-project", help="اكتب ملف مشروع JSON بالعناصر")
    args = ap.parse_args(argv)

    if args.cmd == "office":
        return _office(args)
    try:
        if args.cmd == "template":
            write_template(args.file, args.units)
            print(f"اتعمل القالب: {args.file}")
            return 0
        layer_map = dict(DEFAULT_LAYER_MAP)
        for m in args.map:
            layer, _, kind = m.partition("=")
            if kind not in ELEMENT_TYPES:
                raise ValueError(f"نوع غير معروف في --map: {m}")
            layer_map[layer] = kind
        d = read_dxf(args.file, args.units)
        cands = recognize(d, layer_map, use_text=not args.no_text)
        groups = group_candidates(cands)
        elements, warnings = groups_to_elements(groups, [], args.file)
    except (ValueError, OSError) as e:
        print(f"خطأ: {e}", file=sys.stderr)
        return 1

    st = summary(cands)
    print(f"الوحدة: {d.units} | مستطيلات: {st['total']} | اتعرف عليها: {st['assigned']} "
          f"(layer: {st['layer']}، كتابة: {st['text']}، الاتنين: {st['layer+text']})")
    for el in elements:
        dims = {"column": ("b", "t"), "footing": ("L", "B"), "beam": ("b", "length"), "slab": ("lx", "ly")}[el["type"]]
        print(f"  {el['name']:<16} {ELEMENT_TYPES[el['type']]:<14} × {el['count']:<4} "
              + "  ".join(f"{k}={el[k]:.2f}" for k in dims))
    for w in d.warnings + warnings:
        print(f"  ⚠️ {w}")
    if args.to_project:
        _write_project(args.to_project, f"حصر من {args.file}", elements)
    return 0


def _write_project(path: str, title: str, elements: list[dict]) -> None:
    p = new_project()
    p["name"] = title
    p["elements"] = elements
    with open(path, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)
    print(f"اتكتب المشروع: {path} (راجع التسليح والارتفاعات، دي قيم افتراضية)")


def _office(args) -> int:
    try:
        s = read_office_set(args.files, args.units)
        elements, warnings = office_to_elements(s, [])
    except (ValueError, OSError) as e:
        print(f"خطأ: {e}", file=sys.stderr)
        return 1
    print(f"اللوحات: {len(s.sheets)} | الوحدة: {s.units}")
    if s.slab_area:
        print(f"  بلاطة {s.slab_name}: مساحة {s.slab_area:.1f} م² − فتحات {sum(a for a, _ in s.openings):.1f} م²، "
              f"سمك {s.thickness * 1000:.0f} مم، دروب {len(s.drops)}")
    if s.tendons:
        sm = sum(t.length * t.strands for t in s.tendons)
        print(f"  كابلات: {len(s.tendons)} ({s.system or '؟'}، Ø{s.strand or '؟'})، أسلاك×طول {sm:.0f} م، "
              f"كراسي مرسومة {s.drawn_chairs}")
    for el in elements:
        print(f"  {el['name']:<18} {ELEMENT_TYPES[el['type']]:<16} × {el.get('count', 1)}")
    for w in warnings:
        print(f"  ⚠️ {w}")
    if args.to_project:
        _write_project(args.to_project, f"حصر {s.slab_name or 'لوحات المكتب'}", elements)
    return 0


if __name__ == "__main__":
    sys.exit(main())
