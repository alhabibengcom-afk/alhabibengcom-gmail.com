"""اختبارات العناصر الإضافية والبوست تنشن بقيم محسوبة يدوياً."""
import math

import pytest

from takeoff import run
from takeoff.rebar import count_by_spacing, unit_weight

# ECP، fcu = 30، fy = 400: الجنش 12Ø، و Ld(Ø16) = 777.8 مم
LD16 = 0.75 * (400 / 1.15) * 16 / (4 * 0.30 * math.sqrt(20)) / 1000


def calc(el, **kw):
    p = {"code": "ECP", "concrete_strength": 30, "fy": 400, "elements": [el]}
    p.update(kw)
    return run(p)


def one(el, **kw):
    return calc(el, **kw).elements[0]


def bar(e, mark):
    return next(b for b in e.bars if b.mark == mark)


def test_combined_footing_and_raft_reuse_footing():
    mesh = {"dia_x": 16, "s_x": 150, "dia_y": 16, "s_y": 150}
    cf = one({"type": "combined_footing", "name": "CF1", "L": 5, "B": 2, "H": 0.8, "bottom": mesh, "top": mesh})
    assert cf.kind == "combined_footing" and cf.qty("rc") == pytest.approx(8.0)
    assert len(cf.bars) == 4
    raft = one({"type": "raft", "name": "R1", "L": 20, "B": 15, "H": 1.0, "bottom": mesh})
    assert raft.qty("rc") == pytest.approx(300)
    assert raft.qty("pc") == pytest.approx(20.2 * 15.2 * 0.1)
    bx = bar(raft, "Bx")
    assert bx.n_per_element == count_by_spacing(14.85, 150) == 100
    assert bx.n_laps == 1                                  # 19.85 + جنشين > 12 م
    boq = {l.item: l.net for l in calc({"type": "raft", "name": "R1", "L": 20, "B": 15, "H": 1.0,
                                        "bottom": mesh}).boq()}
    assert boq["خرسانة مسلحة لبشة"] == pytest.approx(300)


def test_strip_footing():
    e = one({"type": "strip_footing", "name": "SF1", "length": 10, "B": 1.2, "H": 0.5,
             "main": {"dia": 12, "s": 150}, "dist": {"dia": 10, "s": 200}})
    assert e.qty("rc") == pytest.approx(6.0)
    m, d = bar(e, "M1"), bar(e, "D1")
    assert m.n_per_element == count_by_spacing(9.85, 150) == 66
    assert m.cut_length == pytest.approx(1.2 - 0.15 + 2 * 0.144)
    assert d.n_per_element == count_by_spacing(1.05, 200) == 6
    assert d.cut_length == pytest.approx(9.85)


def test_tie_beam():
    e = one({"type": "tie_beam", "name": "TB1", "count": 2, "b": 0.3, "h": 0.7, "length": 5,
             "bottom": {"n": 3, "dia": 16}, "top": {"n": 3, "dia": 16}, "stirrups": {"dia": 8, "s": 200}})
    assert e.qty("rc") == pytest.approx(0.3 * 0.7 * 5 * 2)
    assert e.qty("form") == pytest.approx(2 * 0.7 * 5 * 2)         # جانبين بس
    assert e.qty("pc") == pytest.approx(0.5 * 5 * 0.1 * 2)
    assert bar(e, "B1").cut_length == pytest.approx(5 + 2 * (0.5 - 0.05) + 2 * 0.192)
    st = bar(e, "S1")
    assert st.cut_length == pytest.approx(2 * (0.2 + 0.6) + 2 * 0.075)


def test_wall():
    e = one({"type": "wall", "name": "W1", "length": 4, "thickness": 0.25, "height": 3, "faces": 2,
             "vertical": {"dia": 16, "s": 200}, "horizontal": {"dia": 10, "s": 200}})
    assert e.qty("rc") == pytest.approx(3.0)
    assert e.qty("form") == pytest.approx((8 + 0.5) * 3)
    v, h = bar(e, "V1"), bar(e, "H1")
    assert v.n_per_element == 2 * count_by_spacing(3.94, 200) == 40
    assert v.cut_length == pytest.approx(3 + 1.3 * LD16, abs=1e-3)          # وصلة شد
    assert h.n_per_element == 2 * count_by_spacing(2.94, 200) == 30
    assert h.cut_length == pytest.approx(3.94 + 2 * 0.12)
    with pytest.raises(ValueError, match="أوجه"):
        one({"type": "wall", "name": "W", "length": 4, "thickness": 0.25, "height": 3, "faces": 3,
             "vertical": {"dia": 16, "s": 200}, "horizontal": {"dia": 10, "s": 200}})


def test_stair():
    e = one({"type": "stair", "name": "ST1", "going": 3.0, "rise": 1.6, "width": 1.2, "waist": 0.15, "steps": 10,
             "main": {"dia": 16, "s": 150}, "dist": {"dia": 10, "s": 200}})
    incl = math.hypot(3.0, 1.6)                                           # 3.4
    tri = 10 * 0.16 * 0.30 / 2                                            # 0.24 م²
    assert e.qty("rc") == pytest.approx((0.15 * incl + tri) * 1.2)
    assert e.qty("form") == pytest.approx(incl * 1.2 + 10 * 0.16 * 1.2 + 2 * (0.15 * incl + tri))
    m = bar(e, "M1")
    assert m.n_per_element == count_by_spacing(1.15, 150) == 8
    assert m.cut_length == pytest.approx(incl + 2 * LD16, abs=1e-3)
    assert bar(e, "D1").n_per_element == count_by_spacing(incl, 200)


def test_ribbed_slab_one_and_two_way():
    base = {"type": "ribbed_slab", "name": "RS1", "lx": 6, "ly": 5, "thickness": 0.32, "topping": 0.07,
            "rib_width": 0.12, "rib_spacing": 0.52, "rib": {"n": 2, "dia": 12},
            "mesh": {"dia_x": 6, "s_x": 200, "dia_y": 6, "s_y": 200}}
    e = one(base)
    nx = round(5 / 0.52)                                                  # 10 أعصاب
    ribs_plan = nx * 0.12 * 6
    assert e.qty("rc") == pytest.approx(6 * 5 * 0.07 + ribs_plan * 0.25)
    assert e.qty("blocks") == math.ceil((30 - ribs_plan) / (0.40 * 0.20))
    rx = bar(e, "RX")
    assert rx.n_per_element == 20 and rx.cut_length == pytest.approx(5.95 + 2 * 0.144)
    two = one(dict(base, two_way=True))
    ny = round(6 / 0.52)                                                  # 12
    plan2 = nx * 0.12 * 6 + ny * 0.12 * 5 - nx * ny * 0.12 ** 2
    assert two.qty("rc") == pytest.approx(30 * 0.07 + plan2 * 0.25)
    assert bar(two, "RY").n_per_element == ny * 2
    with pytest.raises(ValueError, match="العصب"):
        one(dict(base, rib_width=0.6))


def test_pt_slab_unbonded():
    e = one({"type": "pt_slab", "name": "PT1", "lx": 24, "ly": 16, "thickness": 0.22, "strand": "12.7",
             "system": "unbonded", "stressing_allowance": 0.5, "chair_spacing": 1.0,
             "tendons_x": {"n": 20, "strands": 1}, "tendons_y": {"n": 10, "strands": 4},
             "anchor_zone": {"dia": 12, "n": 2, "length": 1.0}})
    assert e.qty("rc") == pytest.approx(24 * 16 * 0.22)
    strand_m = 20 * 1 * 24.5 + 10 * 4 * 16.5
    assert e.qty("strand") == pytest.approx(strand_m * 0.775 / 1000)
    assert e.qty("anchor_live") == 20 + 40 and e.qty("anchor_dead") == 60
    assert e.qty("duct") == 0
    assert e.qty("chairs") == 20 * 25 + 10 * 17
    az = bar(e, "AZ")
    assert az.total_bars == 120 * 2 and az.weight == pytest.approx(240 * unit_weight(12))


def test_pt_slab_bonded_double_end_and_mild_steel():
    e = one({"type": "pt_slab", "name": "PT2", "lx": 30, "ly": 10, "thickness": 0.25, "strand": "15.2",
             "system": "bonded", "double_end": True, "stressing_allowance": 0.6,
             "tendons_x": {"n": 8, "strands": 5},
             "bottom": {"dia_x": 12, "s_x": 200, "dia_y": 12, "s_y": 200}})
    assert e.qty("strand") == pytest.approx(8 * 5 * (30 + 2 * 0.6) * 1.102 / 1000)
    assert e.qty("anchor_live") == 16 and e.qty("anchor_dead") == 0
    assert e.qty("duct") == pytest.approx(240)
    assert {b.mark for b in e.bars} == {"Bx", "By"}


@pytest.mark.parametrize("bad, msg", [
    ({"system": "x"}, "نظام"), ({"strand": "9.5"}, "قطر الكابل"), ({"tendons_x": {}}, "كابلات"),
])
def test_pt_slab_validation(bad, msg):
    el = {"type": "pt_slab", "name": "P", "lx": 10, "ly": 8, "thickness": 0.2, "tendons_x": {"n": 5, "strands": 1}}
    el.update(bad)
    with pytest.raises(ValueError, match=msg):
        one(el)


def test_boq_order_units_and_strand_waste():
    p = {"code": "ECP", "concrete_strength": 30, "fy": 400, "waste": {"steel": 5},
         "elements": [
             {"type": "pt_slab", "name": "PT", "lx": 10, "ly": 8, "thickness": 0.2,
              "tendons_x": {"n": 5, "strands": 1}, "bottom": {"dia_x": 12, "s_x": 200, "dia_y": 12, "s_y": 200}},
             {"type": "ribbed_slab", "name": "RS", "lx": 6, "ly": 5, "thickness": 0.32, "topping": 0.07,
              "rib_width": 0.12, "rib_spacing": 0.52, "rib": {"n": 2, "dia": 12}},
         ]}
    lines = run(p).boq()
    items = [l.item for l in lines]
    assert items.index("حديد تسليح بلاطات بوست تنشن") < items.index(next(i for i in items if i.startswith("كابلات")))
    strand = next(l for l in lines if l.item.startswith("كابلات"))
    assert strand.unit == "ton" and strand.gross == pytest.approx(strand.net * 1.05)
    blocks = next(l for l in lines if l.item.startswith("بلوكات"))
    assert blocks.unit == "No." and blocks.waste_pct == 0
    assert any("ASTM A416" in str(r) for r in run(p).rules.used.values())
