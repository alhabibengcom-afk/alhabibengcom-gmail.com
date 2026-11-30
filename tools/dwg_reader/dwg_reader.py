#!/usr/bin/env python3
"""
dwg_reader.py - قراءة ملفات DWG (أي إصدار من R12 لحد AutoCAD 2025+) وملفات DXF.

المراحل:
  1. يتعرف على إصدار الملف من أول 6 بايت (بدون أي برنامج خارجي).
  2. يحوّل DWG -> DXF بأول محوّل متاح:
       - ODA File Converter (مجاني، يدعم كل الإصدارات)  <- الموصى به
       - LibreDWG  (dwg2dxf)  مفتوح المصدر، كويس لحد 2018
  3. يقرأ الـ DXF بـ ezdxf (وضع recover لتحمّل الملفات التالفة) ويطلع:
     الإصدار، الوحدة، الطبقات وعدد العناصر، البلوكات وعددها، النصوص، الحدود (Extents).

الاستخدام:
  python dwg_reader.py file.dwg
  python dwg_reader.py folder/ --excel report.xlsx      # كل ملفات المجلد
  python dwg_reader.py file.dwg --texts --json out.json
  python dwg_reader.py file.dwg --keep-dxf out_dxf/     # احتفظ بالـ DXF المحوّل

المتطلبات:  pip install ezdxf openpyxl
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

# ---------------------------------------------------------------- الإصدارات
DWG_VERSIONS = {
    "MC0.0": "DWG R1.0", "AC1.2": "R1.2", "AC1.4": "R1.4", "AC1.50": "R2.05",
    "AC2.10": "R2.10", "AC1001": "R2.2", "AC1002": "R2.5", "AC1003": "R2.6",
    "AC1004": "R9", "AC1006": "R10", "AC1009": "R11/R12",
    "AC1012": "R13", "AC1014": "R14", "AC1015": "AutoCAD 2000-2002",
    "AC1018": "AutoCAD 2004-2006", "AC1021": "AutoCAD 2007-2009",
    "AC1024": "AutoCAD 2010-2012", "AC1027": "AutoCAD 2013-2017",
    "AC1032": "AutoCAD 2018-2025+",
}
INSUNITS = {0: "بدون وحدة", 1: "inch", 2: "foot", 4: "mm", 5: "cm", 6: "m", 7: "km"}
TO_METER = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0, 7: 1000.0}


def detect_version(path: Path) -> tuple[str, str]:
    """يرجع (الكود، اسم الإصدار) من رأس الملف."""
    with open(path, "rb") as f:
        head = f.read(6)
    code = head.decode("ascii", "replace").rstrip("\x00")
    for k in sorted(DWG_VERSIONS, key=len, reverse=True):
        if code.startswith(k):
            return k, DWG_VERSIONS[k]
    return code, "غير معروف (قد لا يكون DWG أو الملف تالف)"


# ---------------------------------------------------------------- المحوّلات
def find_oda() -> str | None:
    env = os.environ.get("ODA_CONVERTER")
    if env and Path(env).exists():
        return env
    for name in ("ODAFileConverter", "ODAFileConverter.exe"):
        p = shutil.which(name)
        if p:
            return p
    candidates = []
    for root in (r"C:\Program Files\ODA", r"C:\Program Files (x86)\ODA"):
        if Path(root).exists():
            candidates += sorted(Path(root).glob("ODAFileConverter*/ODAFileConverter.exe"), reverse=True)
    candidates += [Path("/usr/bin/ODAFileConverter"),
                   Path("/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter")]
    for c in candidates:
        if Path(c).exists():
            return str(c)
    return None


def convert_with_oda(exe: str, dwg: Path, out_dir: Path) -> Path:
    src = Path(tempfile.mkdtemp(prefix="dwg_in_"))
    try:
        shutil.copy2(dwg, src / dwg.name)
        # in out ver type recurse audit
        cmd = [exe, str(src), str(out_dir), "ACAD2018", "DXF", "0", "1", "*.DWG"]
        env = dict(os.environ)
        if sys.platform.startswith("linux") and not env.get("DISPLAY"):
            if shutil.which("xvfb-run"):
                cmd = ["xvfb-run", "-a"] + cmd
            else:
                env["QT_QPA_PLATFORM"] = "offscreen"
        subprocess.run(cmd, check=True, capture_output=True, timeout=600, env=env)
    finally:
        shutil.rmtree(src, ignore_errors=True)
    out = out_dir / (dwg.stem + ".dxf")
    if not out.exists():
        raise RuntimeError("ODA لم يُخرج ملف DXF")
    return out


def convert_with_libredwg(exe: str, dwg: Path, out_dir: Path) -> Path:
    out = out_dir / (dwg.stem + ".dxf")
    subprocess.run([exe, "-y", "-o", str(out), str(dwg)], capture_output=True, timeout=600)
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError("LibreDWG فشل في التحويل")
    return out


def dwg_to_dxf(dwg: Path, out_dir: Path) -> tuple[Path, str]:
    errors = []
    oda = find_oda()
    if oda:
        try:
            return convert_with_oda(oda, dwg, out_dir), "ODA File Converter"
        except Exception as e:  # noqa: BLE001
            errors.append(f"ODA: {e}")
    lib = shutil.which("dwg2dxf")
    if lib:
        try:
            return convert_with_libredwg(lib, dwg, out_dir), "LibreDWG"
        except Exception as e:  # noqa: BLE001
            errors.append(f"LibreDWG: {e}")
    if not errors:
        errors.append(
            "مفيش محوّل DWG متسطب. نزّل ODA File Converter المجاني من "
            "https://www.opendesign.com/guestfiles/oda_file_converter "
            "أو حدد مكانه بمتغير البيئة ODA_CONVERTER")
    raise RuntimeError(" | ".join(errors))


# ---------------------------------------------------------------- القراءة
def read_dxf(path: Path, want_texts: bool) -> dict:
    import ezdxf
    from ezdxf import recover, bbox

    try:
        doc = ezdxf.readfile(path)
        audit_fixes = 0
    except ezdxf.DXFStructureError:
        doc, auditor = recover.readfile(path)
        audit_fixes = len(auditor.fixes)

    msp = doc.modelspace()
    units = doc.header.get("$INSUNITS", 0)
    layers = Counter()
    types = Counter()
    blocks = Counter()
    texts = []
    for e in msp:
        layers[e.dxf.get("layer", "0")] += 1
        types[e.dxftype()] += 1
        if e.dxftype() == "INSERT":
            blocks[e.dxf.name] += 1
        elif want_texts and e.dxftype() in ("TEXT", "MTEXT"):
            t = e.plain_text() if e.dxftype() == "MTEXT" else e.dxf.text
            if t and t.strip():
                p = e.dxf.insert
                texts.append({"layer": e.dxf.layer, "text": t.strip(),
                              "x": round(p.x, 3), "y": round(p.y, 3)})
    try:
        ext = bbox.extents(msp, fast=True)
        extents = None if not ext.has_data else {
            "min": [round(ext.extmin.x, 3), round(ext.extmin.y, 3)],
            "max": [round(ext.extmax.x, 3), round(ext.extmax.y, 3)],
            "size": [round(ext.size.x, 3), round(ext.size.y, 3)]}
    except Exception:  # noqa: BLE001
        extents = None

    return {
        "dxf_version": doc.dxfversion,
        "units_code": units,
        "units": INSUNITS.get(units, f"code {units}"),
        "to_meter": TO_METER.get(units),
        "entities_total": sum(types.values()),
        "entity_types": dict(types.most_common()),
        "layers_defined": len(doc.layers),
        "layers": dict(layers.most_common()),
        "blocks": dict(blocks.most_common()),
        "layouts": [l.name for l in doc.layouts if l.name != "Model"],
        "extents": extents,
        "audit_fixes": audit_fixes,
        "texts": texts,
    }


def process(path: Path, keep_dir: Path | None, want_texts: bool) -> dict:
    res = {"file": str(path), "name": path.name}
    if path.suffix.lower() == ".dwg":
        code, ver = detect_version(path)
        res.update(version_code=code, version=ver)
        work = keep_dir or Path(tempfile.mkdtemp(prefix="dwg_out_"))
        work.mkdir(parents=True, exist_ok=True)
        try:
            dxf, conv = dwg_to_dxf(path, work)
            res["converter"] = conv
            res.update(read_dxf(dxf, want_texts))
            if keep_dir:
                res["dxf"] = str(dxf)
        except Exception as e:  # noqa: BLE001
            res["error"] = str(e)
        finally:
            if not keep_dir:
                shutil.rmtree(work, ignore_errors=True)
    else:
        try:
            res.update(read_dxf(path, want_texts))
            res["version"] = "DXF " + res["dxf_version"]
        except Exception as e:  # noqa: BLE001
            res["error"] = str(e)
    return res


# ---------------------------------------------------------------- المخرجات
def print_report(r: dict) -> None:
    print("=" * 70)
    print(f"الملف: {r['name']}")
    print(f"الإصدار: {r.get('version', '-')} ({r.get('version_code', r.get('dxf_version', ''))})")
    if "error" in r:
        print(f"خطأ: {r['error']}")
        return
    if r.get("converter"):
        print(f"المحوّل: {r['converter']}")
    print(f"الوحدة: {r['units']}" + (f"  (×{r['to_meter']} = متر)" if r.get("to_meter") else ""))
    if r["extents"]:
        print(f"الحدود: {r['extents']['min']} -> {r['extents']['max']}  المقاس {r['extents']['size']}")
    print(f"عدد العناصر: {r['entities_total']}   الطبقات المعرّفة: {r['layers_defined']}   "
          f"اللوحات (Layouts): {len(r['layouts'])}")
    if r["audit_fixes"]:
        print(f"تم إصلاح {r['audit_fixes']} مشكلة في الملف أثناء القراءة")
    print("\nأنواع العناصر:")
    for k, v in list(r["entity_types"].items())[:15]:
        print(f"  {k:<18}{v}")
    print("\nأكثر الطبقات عناصر:")
    for k, v in list(r["layers"].items())[:20]:
        print(f"  {k:<40}{v}")
    if r["blocks"]:
        print("\nالبلوكات:")
        for k, v in list(r["blocks"].items())[:30]:
            print(f"  {k:<40}{v}")
    if r["texts"]:
        print(f"\nالنصوص ({len(r['texts'])}) - أول 30:")
        for t in r["texts"][:30]:
            print(f"  [{t['layer']}] {t['text']}")


def write_excel(results: list[dict], out: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.rightToLeft = True
    hdr = ["الملف", "الإصدار", "الكود", "المحوّل", "الوحدة", "عدد العناصر",
           "الطبقات", "البلوكات", "عرض (وحدة الرسم)", "ارتفاع", "خطأ"]
    ws.append(hdr)
    for r in results:
        ext = r.get("extents") or {}
        size = ext.get("size", [None, None])
        ws.append([r["name"], r.get("version"), r.get("version_code", r.get("dxf_version")),
                   r.get("converter"), r.get("units"), r.get("entities_total"),
                   len(r.get("layers", {})), sum(r.get("blocks", {}).values()),
                   size[0], size[1], r.get("error")])
    for sheet, key in (("Layers", "layers"), ("Blocks", "blocks")):
        s = wb.create_sheet(sheet)
        s.sheet_view.rightToLeft = True
        s.append(["الملف", "الاسم", "العدد"])
        for r in results:
            for k, v in r.get(key, {}).items():
                s.append([r["name"], k, v])
    if any(r.get("texts") for r in results):
        s = wb.create_sheet("Texts")
        s.sheet_view.rightToLeft = True
        s.append(["الملف", "الطبقة", "النص", "X", "Y"])
        for r in results:
            for t in r.get("texts", []):
                s.append([r["name"], t["layer"], t["text"], t["x"], t["y"]])
    for s in wb.worksheets:
        for c in s[1]:
            c.font = Font(bold=True)
        for col in s.columns:
            s.column_dimensions[col[0].column_letter].width = 22
    wb.save(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="قراءة ملفات DWG/DXF أي إصدار")
    ap.add_argument("inputs", nargs="+", help="ملفات DWG/DXF أو مجلدات")
    ap.add_argument("--texts", action="store_true", help="استخرج النصوص")
    ap.add_argument("--excel", type=Path, help="تقرير Excel")
    ap.add_argument("--json", type=Path, help="تقرير JSON")
    ap.add_argument("--keep-dxf", type=Path, help="مجلد للاحتفاظ بملفات DXF المحوّلة")
    ap.add_argument("--version-only", action="store_true", help="اعرض الإصدار فقط (بدون تحويل)")
    a = ap.parse_args()

    files: list[Path] = []
    for i in a.inputs:
        p = Path(i)
        if p.is_dir():
            files += sorted(x for x in p.rglob("*") if x.suffix.lower() in (".dwg", ".dxf"))
        elif p.exists():
            files.append(p)
        else:
            print(f"غير موجود: {p}", file=sys.stderr)
    if not files:
        print("لا توجد ملفات DWG/DXF", file=sys.stderr)
        return 1

    if a.version_only:
        for f in files:
            if f.suffix.lower() == ".dwg":
                code, ver = detect_version(f)
                print(f"{f.name:<50}{code:<8}{ver}")
            else:
                print(f"{f.name:<50}DXF")
        return 0

    results = [process(f, a.keep_dxf, a.texts) for f in files]
    for r in results:
        print_report(r)
    if a.excel:
        write_excel(results, a.excel)
        print(f"\nExcel: {a.excel}")
    if a.json:
        a.json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON: {a.json}")
    return 0 if all("error" not in r for r in results) else 2


if __name__ == "__main__":
    sys.exit(main())
