"""رسومات تسليح البلاطة + BBS — قيم محسوبة يدوياً.

بلاطة 10×6 م وفتحة 2×1 م من (4,2) لـ (6,3)، شبكة T10@300، غطاء 25 مم، وصلة 0.5 م، سيخ 12 م، تقريب 0.25 م.
"""
import ezdxf
import pytest
from openpyxl import load_workbook

from takeoff.rebar import unit_weight
from takeoff.shop.slab import Run, cut_run, group_marks, mesh_runs, mesh_shop, parse_bar_label, parse_mesh

OUT = [(0, 0), (10, 0), (10, 6), (0, 6)]
HOLE = [(4, 2), (6, 2), (6, 3), (4, 3)]


def test_mesh_runs_rectangle_with_opening():
    # اتجاه X: y = 0.025 + 0.3k لحد 5.975 → 20 سيخ؛ 3 منهم (2.125، 2.425، 2.725) بيتقطعوا بالفتحة
    xs = mesh_runs(OUT, [HOLE], 10, 300, "x", 25, "B")
    assert len(xs) == 17 + 2 * 3
    assert sorted({round(r.length, 3) for r in xs}) == [3.95, 9.95]
    # اتجاه Y: x = 0.025 + 0.3k لحد 9.975 → 34 سيخ؛ 6 منهم (4.225 … 5.725) بيتقطعوا
    ys = mesh_runs(OUT, [HOLE], 10, 300, "y", 25, "B")
    assert len(ys) == 28 + 2 * 6
    assert sorted({round(r.length, 3) for r in ys}) == [1.95, 2.95, 5.95]


def test_cut_run_laps():
    r = Run("B", "x", 10, (0, 0), (25, 0))
    assert [(p.start, p.length) for p in cut_run(r, 0.5, 12)] == [(0, 12), (11.5, 12), (23, pytest.approx(2.0))]
    with pytest.raises(ValueError):
        cut_run(r, 12, 12)


def test_marks_rounding_and_bbs():
    groups, items = mesh_shop(OUT, [HOLE], 10, 300, 25, 0.5, 12, "بلاطة", "B", 0.25)
    # السيخ المنفرد بيتقرب لتحت (9.95 → 9.75) عشان الغطاء
    got = {g.mark: (g.length, g.count) for g in groups}
    assert got == {"BX01": (9.75, 17), "BX02": (3.75, 6),
                   "BY01": (5.75, 28), "BY02": (2.75, 6), "BY03": (1.75, 6)}
    total = 17 * 9.75 + 6 * 3.75 + 28 * 5.75 + 6 * 2.75 + 6 * 1.75
    assert sum(i.weight for i in items) == pytest.approx(total * unit_weight(10))
    # قطعة القفل في سيخ طويل بتتقرب لفوق: 25 م → 12 + 12 + 2.0
    long = [Run("T", "x", 10, (0, 0), (24.9, 0))]
    g = {x.length: x.count for x in group_marks(long, 0.5, 12, step=0.25)}
    assert g == {12.0: 2, 2.0: 1}


def test_parsers():
    assert parse_mesh("Mesh T10@300 B.W.") == (10, 300)
    e = parse_bar_label("10T16@125 L=4950 (T&B)")
    assert (e.n, e.dia, e.length, e.layer) == (10, 16, 4.95, "T&B")


def test_shop_cli(tmp_path, capsys):
    from takeoff.shop.__main__ import main
    doc = ezdxf.new(setup=False)
    msp = doc.modelspace()
    for poly, layer in ((OUT, "S-SLAB-EDGE"), (HOLE, "S-OPENING")):
        for a, b in zip(poly, poly[1:] + poly[:1]):
            msp.add_line(a, b, dxfattribs={"layer": layer})
    msp.add_line((4, 2), (6, 3), dxfattribs={"layer": "S-OPENING"})
    msp.add_line((6, 2), (4, 3), dxfattribs={"layer": "S-OPENING"})
    msp.add_text("SLAB t=200", dxfattribs={"layer": "S-TAG", "height": 0.2, "insert": (1, 1)})
    src, out, bbs = tmp_path / "S-01.dxf", tmp_path / "shop.dxf", tmp_path / "bbs.xlsx"
    doc.saveas(src)
    assert main(["slab", str(src), "-o", str(out), "--bbs", str(bbs)]) == 0
    printed = capsys.readouterr().out
    assert "10 رقم سيخ" in printed and "ECP 203-2020" in printed
    shop = ezdxf.readfile(out)
    assert shop.header["$INSUNITS"] == 6
    texts = {t.dxf.text for t in shop.modelspace().query("TEXT")}
    assert {"BX01 (17)", "TY03 (6)", "BAR BENDING SCHEDULE", "GRAND TOTAL", "DETAILING CHECK - ECP 203-2020"} <= texts
    assert len(shop.modelspace().query("LINE[layer=='S-RFT-TOP-Y']")) == 40
    ws = load_workbook(bbs)["BBS"]
    assert ws.sheet_view.rightToLeft and ws["A2"].value == "BX01" and ws["E2"].value == 9750
    assert load_workbook(bbs)["مراجعة الكود"]["A2"].value == "أقل تسليح (لكل اتجاه)"
    assert main(["slab", str(src), "-o", str(out), "--pt", "--layers", "T"]) == 0
    assert "ACI 318-19، بلاطة بوست تنشن" in capsys.readouterr().out
    assert main(["slab", str(src), "-o", str(out), "--mesh", "10@300"]) == 2
