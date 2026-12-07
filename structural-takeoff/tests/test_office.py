"""قراءة لوحات المكتب (أبعاد خرسانة + كابلات بوست تنشن) — قيم محسوبة يدوياً."""
import math
import os
import shutil

import ezdxf
import pytest

from takeoff.dxf.office import office_to_elements, read_office_set
from takeoff.project import run


def _lines(msp, layer, pts, close=False):
    if close:
        pts = pts + [pts[0]]
    for a, b in zip(pts, pts[1:]):
        msp.add_line(a, b, dxfattribs={"layer": layer})


def _text(msp, layer, txt, at):
    msp.add_text(txt, dxfattribs={"layer": layer, "height": 0.2, "insert": at})


def _square(cx, cy, a, b, angle=0.0):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in ((-a / 2, -b / 2), (a / 2, -b / 2),
                                                                     (a / 2, b / 2), (-a / 2, b / 2))]


def _background(msp):
    """البلاطة 20×10 (ضلع مقسوم لجزئين) — موجودة في كل اللوحات."""
    _lines(msp, "S-SLAB-EDGE", [(0, 0), (12, 0), (20, 0), (20, 10), (0, 10)], close=True)


@pytest.fixture
def sheets(tmp_path):
    # ---- لوحة أبعاد الخرسانة (بالمتر، من غير $INSUNITS)
    doc = ezdxf.new(setup=False)
    msp = doc.modelspace()
    _background(msp)
    _text(msp, "S-SHEET-TEXT", "1. Slab T-1: t = 220 mm U.N.O.", (0, -3))
    _text(msp, "S-TAG", "SLAB t=220 - T.O.S. +3.00", (5, 5))
    # فتحة 2×1 بالـ X
    _lines(msp, "S-OPENING", [(15, 7), (17, 7), (17, 8), (15, 8)], close=True)
    _lines(msp, "S-OPENING", [(15, 7), (17, 8)])
    _lines(msp, "S-OPENING", [(17, 7), (15, 8)])
    # دروب 3×3
    _lines(msp, "S-DROP", [(2, 2), (5, 2), (5, 5), (2, 5)], close=True)
    _text(msp, "S-TAG", "DROP t=450", (3, 3))
    # أعمدة: 50×50، 50×50 مايل 45°، 30×60
    for cx, cy, a, b, ang in ((3.5, 3.5, 0.5, 0.5, 0), (10, 5, 0.5, 0.5, 45), (18, 2, 0.3, 0.6, 0)):
        p = _square(cx, cy, a, b, ang)
        msp.add_solid([p[0], p[1], p[3], p[2]], dxfattribs={"layer": "S-COLS-FILL"})
    # كمرة 6 م بعرض 25 سم
    _lines(msp, "S-BEAM", [(6, 9.75), (12, 9.75)])
    _lines(msp, "S-BEAM", [(6, 10), (12, 10)])
    _text(msp, "S-TAG", "B1 (250x700)", (8, 9.2))
    conc = tmp_path / "S-01.dxf"
    doc.saveas(conc)

    # ---- لوحة الكابلات
    doc = ezdxf.new(setup=False)
    msp = doc.modelspace()
    _background(msp)
    _text(msp, "S-SHEET-TEXT", "1. Strands 12.7 mm, 7-wire low relax.", (0, -3))
    _text(msp, "S-SHEET-TEXT", "2. Bonded system - flat galv. ducts", (0, -3.5))
    # X-01: 3 أسلاك، طرف حي يسار وطرف ميت يمين، 19 كرسي
    _lines(msp, "S-TENDON-X", [(0, 2), (7, 2), (14, 2), (20, 2)])
    for x in range(1, 20):
        _lines(msp, "S-TENDON-X", [(x, 1.86), (x, 2.14)])
    msp.add_circle((-1.2, 2), 0.2, dxfattribs={"layer": "S-STR-BUB"})
    _text(msp, "S-STR-BUB", "3S", (-1.3, 1.95))
    _text(msp, "S-TID-TAG", "X-01", (-2.2, 2))
    _text(msp, "S-TID-TAG", "X-01", (20.3, 2))
    _lines(msp, "S-DEAD", [(20, 1.88), (20, 2.12)])
    _lines(msp, "S-DEAD", [(20.08, 1.88), (20.08, 2.12)])
    # X-02: 5 أسلاك، شد من الطرفين، والدايرة بعيدة (مزاحة) عن الطرف
    _lines(msp, "S-TENDON-X", [(0, 6), (20, 6)])
    for cx in (-1.2, 28.4):
        msp.add_circle((cx, 6), 0.2, dxfattribs={"layer": "S-STR-BUB"})
        _text(msp, "S-STR-BUB", "5S", (cx - 0.1, 5.95))
    _text(msp, "S-TID-TAG", "X-02", (-2.2, 6))
    pt = tmp_path / "S-07.dxf"
    doc.saveas(pt)
    return conc, pt, tmp_path


def test_office_set_reads_drawings(sheets):
    conc, pt, tmp = sheets
    dup = tmp / "S-07-copy.dxf"
    shutil.copy(pt, dup)
    s = read_office_set([str(conc), str(pt), str(dup)])
    assert s.units == "m" and len(s.sheets) == 2
    assert any("نفس ملف" in w for w in s.warnings)
    assert s.slab_name == "T-1" and s.thickness == pytest.approx(0.22)
    assert s.slab_area == pytest.approx(200) and s.slab_perimeter == pytest.approx(60)
    assert s.openings == [pytest.approx((2.0, 6.0))]
    assert s.drops == [{"area": 9.0, "perimeter": 12.0, "thickness": 0.45}]
    assert dict(s.columns) == {(0.5, 0.5): 2, (0.3, 0.6): 1}
    assert s.beams == [{"length": 6.0, "b": 0.25, "name": "B1", "h": 0.7}]
    t = {x.id: (x.length, x.strands, x.live_ends) for x in s.tendons}
    assert t == {"X-01": (20.0, 3, 1), "X-02": (20.0, 5, 2)}
    assert s.drawn_chairs == 19 and s.system == "bonded" and s.strand == "12.7"


def test_office_elements_quantities(sheets):
    conc, pt, _ = sheets
    els, warnings = office_to_elements(read_office_set([str(conc), str(pt)]), [])
    slab = els[0]
    assert slab["type"] == "pt_slab" and slab["name"] == "بلاطة T-1"
    assert slab["area"] == pytest.approx(198) and slab["perimeter"] == pytest.approx(66)
    res = run({"code": "ECP", "concrete_strength": 35, "fy": 400, "elements": els})
    e = res.elements[0]
    # خرسانة = 198×0.22 + 3×3×(0.45−0.22)
    assert e.qty("rc") == pytest.approx(198 * 0.22 + 9 * 0.23)
    # شدات = قاع (198 − قاع الكمرة 6×0.25) + حواف 66×0.22 + جوانب الدروب 12×0.23
    assert e.qty("form") == pytest.approx(198 - 1.5 + 66 * 0.22 + 12 * 0.23)
    # أسلاك بذيل 0.6 م (قاعدة المكتب): 3×(20+0.6) + 5×(20+2×0.6) = 167.8 م × 0.775 كجم/م
    assert e.qty("strand") == pytest.approx(167.8 * 0.775 / 1000)
    # مترابط: مرساة لكل كابل، متقسمة بعدد الأسلاك؛ X-01 حي+ميت، X-02 حيين
    lines = {(q.key, q.description): q.value for q in e.quantities}
    assert lines[("anchor_live", "مراسي شد حية 3 أسلاك (مترابط)")] == 1
    assert lines[("anchor_live", "مراسي شد حية 5 أسلاك (مترابط)")] == 2
    assert lines[("anchor_dead", "مراسي ميتة 3 أسلاك (مترابط)")] == 1 and e.qty("anchor_dead") == 1
    assert lines[("duct", "دكت لكابلات 5 أسلاك")] == pytest.approx(20) and e.qty("duct") == pytest.approx(40)
    # الكراسي بالقاعدة كل 1 م: 2×(20+1)؛ الخوابير سلك لكل مرساة (طرفين)؛ الوصلات ⌈20/5⌉−1 لكل كابل
    assert e.qty("chairs") == 42 and e.qty("wedges") == (3 + 5) * 2 and e.qty("pockets") == 3
    assert e.qty("couplers") == 6 and e.qty("grout") == pytest.approx(20 * 0.00089 + 20 * 0.00105)
    cols = {x["name"]: x for x in els if x["type"] == "column"}
    assert cols["C 50×50"]["count"] == 2 and cols["C 30×60"]["t"] == pytest.approx(0.6)
    beam = next(x for x in els if x["type"] == "beam")
    assert beam["name"] == "B1" and beam["h"] == 0.7 and beam["slab_thickness"] == pytest.approx(0.22)
    assert any("الأعمدة" in w for w in warnings)


def test_tendons_only_and_detail_sheet(sheets, tmp_path):
    _, pt, _ = sheets
    # لوحة تفاصيل فيها خط كابل من غير دواير أسلاك → ما تتحسبش
    doc = ezdxf.new(setup=False)
    _lines(doc.modelspace(), "S-TENDON-X", [(0, 0), (5, 0)])
    det = tmp_path / "S-12.dxf"
    doc.saveas(det)
    s = read_office_set([str(pt), str(det)])
    assert len(s.tendons) == 2 and any("لوحة تفاصيل" in w for w in s.warnings)
    # لوحة الكابلات فيها حد البلاطة كخلفية، فالخرسانة بتتقري منها مع تنبيه
    assert s.slab_area == pytest.approx(200) and any("مفيش لوحة أبعاد" in w for w in s.warnings)


def test_pt_slab_tendon_list_validation():
    from takeoff.elements import Settings, calc_pt_slab
    from takeoff.project import build_settings
    st: Settings = build_settings({"code": "ACI"})
    spec = {"name": "P", "area": 100, "perimeter": 40, "thickness": 0.2,
            "tendons": [{"id": "A", "length": 10, "strands": 2, "live_ends": 3}]}
    with pytest.raises(ValueError, match="الأطراف الحية"):
        calc_pt_slab(spec, st)
    spec["tendons"][0]["live_ends"] = 1
    spec["bottom"] = {"dia_x": 12, "s_x": 200, "dia_y": 12, "s_y": 200}
    with pytest.raises(ValueError, match="الشبكة"):
        calc_pt_slab(spec, st)


def test_office_cli(sheets, tmp_path, capsys):
    from takeoff.dxf.__main__ import main
    conc, pt, _ = sheets
    out = tmp_path / "p.json"
    assert main(["office", str(conc), str(pt), "--to-project", str(out)]) == 0
    assert "كابلات: 2" in capsys.readouterr().out and os.path.exists(out)


def test_beam_schedule_sheet(tmp_path):
    """جدول الكمرات (S-DET-TXT): البحور والتسليح من نفس العمود، والقطاع من العنوان."""
    doc = ezdxf.new()
    msp = doc.modelspace()
    _text(msp, "S-SHEET-TEXT", "EDGE BEAMS 250x700", (0, 10))
    _text(msp, "S-DET-TXT", "B1  spans 4.00 + 6.00 m", (0, 8))
    _text(msp, "S-DET-TXT", "TOP 3T16  BOT 2T16", (0, 7))
    _text(msp, "S-DET-TXT", "STIRRUPS T10@200 (2 legs); skin 1T12 e.f.", (0, 6))
    _text(msp, "S-DET-TXT", "B2  spans 5.00 m", (10, 8))
    _text(msp, "S-DET-TXT", "BOT 4T18", (10, 7))
    _text(msp, "S-DET-TXT", "STIRRUPS T8@150", (10, 6))
    p = str(tmp_path / "sched.dxf")
    doc.saveas(p)
    s = read_office_set([p])
    b1, b2 = s.beam_schedule["B1"], s.beam_schedule["B2"]
    assert b1["spans"] == [4.0, 6.0] and (b1["b"], b1["h"]) == (0.25, 0.7)
    assert b1["top"] == {"n": 3, "dia": 16} and b1["bottom"] == {"n": 2, "dia": 16}
    assert b1["stirrups"] == {"dia": 10, "s": 200} and b1["skin"] == {"n": 2, "dia": 12}
    assert "top" not in b2 and b2["bottom"] == {"n": 4, "dia": 18} and b2["stirrups"] == {"dia": 8, "s": 150}


def test_beam_office_rules_hand_calc():
    """بحور 4+6، ركائز 0.5: علوي 0.3(يمين+شمال)+0.5، سفلي وskin 10+2×0.3، كانات @200 في ربع البحر و@200 في النص."""
    r = run({"code": "ECP", "concrete_strength": 35, "fy": 500, "elements": [
        {"type": "beam", "name": "B1", "b": 0.25, "h": 0.7, "length": 10, "support_width": 0.5,
         "spans": [4, 6], "top": {"n": 3, "dia": 16}, "bottom": {"n": 2, "dia": 16},
         "skin": {"n": 2, "dia": 12}, "stirrups": {"dia": 10, "s": 200}}]})
    bars = {b.mark: b for b in r.elements[0].bars}
    assert bars["B1"].segments == [0.3, 10.0, 0.3] and bars["B1"].n_per_element == 2
    assert [bars[m].segments[0] for m in ("T1", "T2", "T3")] == [1.7, 2.3, 3.5]
    assert all(bars[m].n_per_element == 3 for m in ("T1", "T2", "T3"))
    assert bars["SK"].segments == [10.6]
    # بحر 4: 2×5 + 10 = 20؛ بحر 6: 2×8 + 15 = 31
    assert bars["S1"].n_per_element == 51
