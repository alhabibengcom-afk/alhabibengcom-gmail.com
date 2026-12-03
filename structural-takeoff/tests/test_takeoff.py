"""اختبارات بقيم محسوبة يدوياً."""
import json
import math
from pathlib import Path

import pytest
from openpyxl import load_workbook

from takeoff import CodeRules, export_excel, list_versions, load_project, run, save_project, unit_weight
from takeoff.__main__ import main
from takeoff.rebar import count_by_spacing, laps_needed

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
UW16 = math.pi * 0.016 ** 2 / 4 * 7850  # 1.5783 kg/m


def project(*elements, **kw):
    p = {"name": "test", "code": "ECP", "concrete_strength": 30, "fy": 400, "elements": list(elements)}
    p.update(kw)
    return p


# ------------------------------------------------------------------ الحديد
def test_unit_weight():
    assert unit_weight(16) == pytest.approx(1.578, abs=1e-3)
    assert unit_weight(10) == pytest.approx(0.617, abs=1e-3)


def test_count_by_spacing_floating_point():
    # 1.65 / 0.15 = 10.999999... لازم تطلع 11 مسافة = 12 سيخ
    assert count_by_spacing(1.65, 150) == 12
    assert count_by_spacing(1.85, 150) == 13


def test_laps_needed():
    assert laps_needed(11.9, 1.0, 12) == 0
    assert laps_needed(12.0, 1.0, 12) == 0
    assert laps_needed(15.0, 1.0, 12) == 1
    assert laps_needed(23.0, 1.0, 12) == 1     # 12 + (12 − 1) = 23
    assert laps_needed(23.1, 1.0, 12) == 2
    with pytest.raises(ValueError):
        laps_needed(20, 13, 12)


# ------------------------------------------------------------------ الكود
def test_ecp_development_length():
    r = CodeRules("ECP", 30, 400)
    # fbu = 0.30√(30/1.5) = 1.3416 ; Ld = 0.75 × (400/1.15) × 16 / (4 × 1.3416) = 777.8
    assert r.development_length(16) == pytest.approx(777.8, abs=0.5)
    assert r.development_length(16, top=True) == pytest.approx(1.3 * 777.8, abs=0.5)
    assert r.lap_length(16) == pytest.approx(1.3 * 777.8, abs=0.5)
    assert r.lap_length(16, compression=True) == pytest.approx(777.8, abs=0.5)
    assert r.hook_90(16) == pytest.approx(192)
    assert r.stirrup_hook(8) == pytest.approx(75)      # 6×8 = 48 < 75
    assert any(not ref.verified for ref in r.used.values())


def test_ecp_minimum_development_length():
    # خرسانة قوية: المعادلة تدي أقل من 40Ø فالحد الأدنى يحكم
    r = CodeRules("ECP", 80, 240)
    assert r.development_length(10) == pytest.approx(400)


def test_aci_development_and_laps():
    r = CodeRules("ACI", 28, 420)
    assert r.development_length(16) == pytest.approx(420 / (2.1 * math.sqrt(28)) * 16, abs=0.1)   # 604.7
    assert r.development_length(25) == pytest.approx(420 / (1.7 * math.sqrt(28)) * 25, abs=0.1)   # 1167.3
    assert r.lap_length(16) == pytest.approx(1.3 * 604.7, abs=0.5)
    assert r.lap_length(16, compression=True) == pytest.approx(0.071 * 420 * 16, abs=0.1)       # 477.1
    assert r.stirrup_hook(16) == pytest.approx(96)


def test_lap_override():
    r = CodeRules("ECP", 30, 400, lap_override=50)
    assert r.lap_length(16) == pytest.approx(800)
    assert r.lap_length(16, compression=True) == pytest.approx(800)


def test_invalid_code():
    with pytest.raises(ValueError):
        CodeRules("BS", 30, 400)


# ------------------------------------------------------------------ العناصر
def test_footing():
    res = run(project({"type": "footing", "name": "F1", "count": 1, "L": 2.0, "B": 1.8, "H": 0.6,
                       "bottom": {"dia_x": 16, "s_x": 150, "dia_y": 16, "s_y": 150}}))
    e = res.elements[0]
    assert e.qty("rc") == pytest.approx(2.16)
    assert e.qty("form") == pytest.approx(4.56)
    assert e.qty("pc") == pytest.approx(2.2 * 2.0 * 0.1)
    bx, by = e.bars
    assert (bx.n_per_element, by.n_per_element) == (12, 13)
    assert bx.cut_length == pytest.approx(1.85 + 2 * 0.192)
    assert by.cut_length == pytest.approx(1.65 + 2 * 0.192)
    assert sum(b.weight for b in e.bars) == pytest.approx((12 * 2.234 + 13 * 2.034) * UW16)


def test_footing_count_multiplies():
    one = run(project({"type": "footing", "name": "F", "count": 1, "L": 2, "B": 2, "H": 0.5,
                       "bottom": {"dia_x": 12, "s_x": 200, "dia_y": 12, "s_y": 200}}))
    four = run(project({"type": "footing", "name": "F", "count": 4, "L": 2, "B": 2, "H": 0.5,
                        "bottom": {"dia_x": 12, "s_x": 200, "dia_y": 12, "s_y": 200}}))
    assert four.steel_total == pytest.approx(4 * one.steel_total)
    assert four.elements[0].qty("rc") == pytest.approx(4 * one.elements[0].qty("rc"))


def test_column():
    res = run(project({"type": "column", "name": "C1", "count": 1, "b": 0.25, "t": 0.5, "height": 3.2,
                       "bars": {"n": 8, "dia": 16}, "stirrups": {"dia": 8, "s": 150}}))
    e = res.elements[0]
    assert e.qty("rc") == pytest.approx(0.4)
    assert e.qty("form") == pytest.approx(4.8)
    main_bars, st = e.bars
    assert main_bars.total_bars == 8
    assert main_bars.cut_length == pytest.approx(3.2 + 0.7778, abs=1e-3)    # وصلة ضغط = Ld
    assert st.n_per_element == 22
    assert st.cut_length == pytest.approx(2 * (0.17 + 0.42) + 2 * 0.075)


def test_column_top_floor_has_hook_not_lap():
    res = run(project({"type": "column", "name": "C1", "count": 1, "b": 0.3, "t": 0.3, "height": 3.0,
                       "top_floor": True, "bars": {"n": 4, "dia": 16}, "stirrups": {"dia": 8, "s": 200}}))
    assert res.elements[0].bars[0].cut_length == pytest.approx(3.0 - 0.04 + 0.192)


def test_beam_concrete_below_slab_and_laps():
    res = run(project({"type": "beam", "name": "B2", "count": 1, "b": 0.25, "h": 0.70, "length": 14.0,
                       "slab_thickness": 0.14, "support_width": 0.5,
                       "bottom": {"n": 4, "dia": 18}, "stirrups": {"dia": 10, "s": 150}}))
    e = res.elements[0]
    assert e.qty("rc") == pytest.approx(0.25 * 0.56 * 14)
    assert e.qty("form") == pytest.approx((0.25 + 2 * 0.56) * 14)
    bottom = e.bars[0]
    assert bottom.shape_length == pytest.approx(14 + 2 * 0.47 + 2 * 0.216)    # 15.372
    lap = 1.3 * 0.75 * (400 / 1.15) * 18 / (4 * 0.30 * math.sqrt(20)) / 1000  # 1.1375 م
    assert bottom.n_laps == 1
    assert bottom.cut_length == pytest.approx(15.372 + lap, abs=1e-3)


def test_slab_and_edge_formwork():
    res = run(project({"type": "slab", "name": "S1", "count": 1, "lx": 5, "ly": 4, "thickness": 0.15,
                       "edge_formwork": True, "end_hooks": False,
                       "bottom": {"dia_x": 10, "s_x": 200, "dia_y": 10, "s_y": 200}}))
    e = res.elements[0]
    assert e.qty("rc") == pytest.approx(3.0)
    assert e.qty("form") == pytest.approx(20 + 2 * 9 * 0.15)
    bx = e.bars[0]
    assert bx.n_per_element == count_by_spacing(3.95, 200) == 20
    assert bx.cut_length == pytest.approx(4.95)


def test_extra_bars():
    res = run(project({"type": "beam", "name": "B", "count": 2, "b": 0.25, "h": 0.5, "length": 4,
                       "stirrups": {"dia": 8, "s": 200},
                       "extra_bars": [{"dia": 16, "n": 2, "segments": [1.5], "top": True}]}))
    extra = res.elements[0].bars[-1]
    assert extra.total_bars == 4
    assert extra.weight == pytest.approx(4 * 1.5 * UW16)


@pytest.mark.parametrize("spec, msg", [
    ({"type": "wall", "name": "W"}, "نوع عنصر"),
    ({"type": "footing", "name": "F", "L": 2, "B": 2}, "'H'"),
    ({"type": "footing", "name": "F", "L": -2, "B": 2, "H": 0.5}, "أكبر من صفر"),
    ({"type": "beam", "name": "B", "b": 0.25, "h": 0.5, "length": 4, "slab_thickness": 0.5,
      "stirrups": {"dia": 8, "s": 200}}, "سمك البلاطة"),
])
def test_validation_errors(spec, msg):
    with pytest.raises(ValueError, match=msg):
        run(project(spec))


def test_duplicate_names():
    el = {"type": "slab", "name": "S", "lx": 4, "ly": 4, "thickness": 0.15,
          "bottom": {"dia_x": 10, "s_x": 200, "dia_y": 10, "s_y": 200}}
    with pytest.raises(ValueError, match="متكررة"):
        run(project(el, dict(el)))


# ------------------------------------------------------------------ المشروع والتصدير
def test_example_project_totals_consistent():
    p = json.loads((EXAMPLES / "villa.json").read_text(encoding="utf-8"))
    res = run(p)
    by_dia = sum(d["weight"] for d in res.steel_by_dia().values())
    by_kind = sum(res.steel_by_kind().values())
    assert by_dia == pytest.approx(res.steel_total)
    assert by_kind == pytest.approx(res.steel_total)
    boq = {line.item: line for line in res.boq()}
    assert boq["خرسانة مسلحة قواعد"].net == pytest.approx(6 * 2.16 + 3 * 2.6 * 2.4 * 0.7)
    assert boq["خرسانة مسلحة قواعد"].gross == pytest.approx(boq["خرسانة مسلحة قواعد"].net * 1.02)
    steel_boq = sum(line.net for line in res.boq() if line.unit == "ton")
    assert steel_boq == pytest.approx(res.steel_total / 1000)


def test_excel_export(tmp_path):
    p = json.loads((EXAMPLES / "villa.json").read_text(encoding="utf-8"))
    res = run(p)
    out = tmp_path / "out.xlsx"
    export_excel(res, str(out))
    wb = load_workbook(out)
    assert wb.sheetnames == ["جدول الكميات", "العناصر", "تفريد الحديد", "الحديد حسب القطر", "الفروض والمراجع"]
    bbs = wb["تفريد الحديد"]
    assert bbs.max_row == len(res.bars) + 2
    assert bbs.cell(row=bbs.max_row, column=15).value == pytest.approx(res.steel_total)
    assert wb["جدول الكميات"].sheet_view.rightToLeft


def test_storage_roundtrip_and_versions(tmp_path):
    db = str(tmp_path / "p.takeoff")
    p = project({"type": "slab", "name": "S", "lx": 4, "ly": 4, "thickness": 0.15,
                 "bottom": {"dia_x": 10, "s_x": 200, "dia_y": 10, "s_y": 200}})
    v1 = save_project(db, p, "أول نسخة")
    p2 = dict(p, name="معدل")
    v2 = save_project(db, p2)
    assert load_project(db) == p2
    assert load_project(db, v1) == p
    assert [v[0] for v in list_versions(db)] == [v1, v2]
    with pytest.raises(ValueError):
        load_project(db, 999)


def test_cli(tmp_path, capsys):
    out, db = tmp_path / "v.xlsx", tmp_path / "v.takeoff"
    assert main([str(EXAMPLES / "villa.json"), "-o", str(out), "--save", str(db)]) == 0
    assert out.exists() and db.exists()
    assert main(["--load", str(db)]) == 0
    assert "حديد تسليح" in capsys.readouterr().out


def test_cli_error_returns_1(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"elements": []}), encoding="utf-8")
    assert main([str(bad)]) == 1
    assert "خطأ" in capsys.readouterr().err
