"""اختبارات قراءة DXF والتعرف بالـ 3 طرق."""
import json

import ezdxf
import pytest

from takeoff import run
from takeoff.dxf import (
    assign_manual, group_candidates, groups_to_elements, read_dxf, recognize, write_template,
)
from takeoff.dxf.__main__ import main as dxf_main
from takeoff.dxf.recognize import parse_label, parse_size

from dxf_fixtures import build_plan, rect, text


@pytest.fixture
def plan(tmp_path):
    return build_plan(str(tmp_path / "plan.dxf"))


def by_name(elements):
    return {e["name"]: e for e in elements}


# ------------------------------------------------------------------ قراءة
def test_reader_units_rects_texts(plan):
    d = read_dxf(plan)
    assert d.units == "cm" and d.scale == 0.01
    # 4 + بلوك + مايل + 2 + 3 قواعد + كمرة + إطار = 13 (المفتوح واللي فيه قوس مش محسوبين)
    assert len(d.rects) == 13
    block_rect = [r for r in d.rects if r.layer == "STR"]
    assert len(block_rect) == 1 and block_rect[0].sides == pytest.approx((0.25, 0.50))
    rotated = [r for r in d.rects if abs(r.center[0] - 20.0) < 0.5]
    assert rotated and rotated[0].short == pytest.approx(0.25) and rotated[0].long == pytest.approx(0.50)
    assert any(t.text == "25x50" for t in d.texts)
    assert d.segments


def test_units_override_and_missing_units(tmp_path):
    p = build_plan(str(tmp_path / "p.dxf"), units_code=0)
    d = read_dxf(p)
    assert d.units == "mm" and d.warnings               # مفيش وحدة: مليمتر + تحذير
    d2 = read_dxf(p, units="cm")
    assert d2.rects[0].short == pytest.approx(0.25)


def test_bad_file(tmp_path):
    bad = tmp_path / "x.dxf"
    bad.write_text("not a dxf")
    with pytest.raises(ValueError):
        read_dxf(str(bad))
    with pytest.raises(ValueError):
        read_dxf(str(tmp_path / "missing.dxf"))


# ------------------------------------------------------------------ تحليل الكتابة
@pytest.mark.parametrize("s, expected", [
    ("C1", ("column", "C1")), ("c-12", ("column", "C12")), ("F 3a", ("footing", "F3A")),
    ("B12 (25x60)", ("beam", "B12")), ("S1", ("slab", "S1")),
    ("PLAN", None), ("Section", None), ("C1234", None), ("C1.5m", ("column", "C1")),
])
def test_parse_label(s, expected):
    assert parse_label(s) == expected


@pytest.mark.parametrize("s, expected", [
    ("25x50", (0.25, 0.50)), ("50*25", (0.25, 0.50)), ("250×500", (0.25, 0.50)), ("C1", None),
])
def test_parse_size(s, expected):
    r = parse_size(s)
    assert (r is None and expected is None) or r == pytest.approx(expected)


# ------------------------------------------------------------------ الطرق التلاتة
def test_recognize_layers_and_text(plan):
    d = read_dxf(plan)
    cands = recognize(d)
    els, warnings = groups_to_elements(group_candidates(cands), [], plan)
    e = by_name(els)
    assert e["C1"]["count"] == 6                         # جوه، بلوك، مايل
    assert (e["C1"]["b"], e["C1"]["t"]) == (0.25, 0.5)
    assert e["C2"]["count"] == 2 and (e["C2"]["b"], e["C2"]["t"]) == (0.3, 0.6)
    assert e["F1"]["count"] == 2 and (e["F1"]["B"], e["F1"]["L"]) == (1.8, 2.0)
    assert "F?220x220" in e and e["F?220x220"]["count"] == 1   # layer من غير اسم
    assert e["B1"]["length"] == 4.5 and e["B1"]["b"] == 0.25
    assert e["F1"]["source"]["method"] == ["layer+text"]
    assert e["C1"]["source"]["method"] == ["text"]
    assert any("30x70" in w for w in warnings)            # الأبعاد المكتوبة غلط
    assert not any("25x50" in w for w in warnings)
    frame = [c for c in cands if c.rect.layer == "FRAME"][0]
    assert not frame.assigned


def test_layer_only_and_custom_map(plan):
    d = read_dxf(plan)
    cands = recognize(d, {"S-FOOTING": "footing", "STR": "column"}, use_text=False)
    els = by_name(groups_to_elements(group_candidates(cands), [], plan)[0])
    assert els["C?25x50"]["count"] == 1                   # البلوك بس (layer STR)
    footing = [e for e in els.values() if e["type"] == "footing"]
    assert sum(e["count"] for e in footing) == 3


def test_manual_assignment_overrides(plan):
    d = read_dxf(plan)
    cands = recognize(d)
    frame = next(c for c in cands if c.rect.layer == "FRAME")
    c1_ids = {c.rect.id for c in cands if c.label == "C1"}
    assert assign_manual(cands, {frame.rect.id}, "slab", "S-test") == 1
    assign_manual(cands, set(list(c1_ids)[:2]), "column", "C9")
    assign_manual(cands, {next(c.rect.id for c in cands if c.label == "B1")}, None, None)
    els = by_name(groups_to_elements(group_candidates(cands), [], plan)[0])
    assert els["S-test"]["lx"] == 42.0 and els["S-test"]["source"]["method"] == ["manual"]
    assert els["C9"]["count"] == 2 and els["C1"]["count"] == 4
    assert not any(e["type"] == "beam" for e in els.values())


def test_label_inside_column_inside_footing(tmp_path):
    """العمود مرسوم جوه القاعدة واسمه جوه الاتنين: الاسم يروح للأصغر."""
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 6   # متر
    msp = doc.modelspace()
    rect(msp, 0, 0, 2, 2)
    rect(msp, 0.875, 0.75, 0.25, 0.5)
    text(msp, "C1", 0.9, 0.9, h=0.1)
    text(msp, "F1", 0.2, 0.2, h=0.1)
    p = str(tmp_path / "f.dxf")
    doc.saveas(p)
    els = by_name(groups_to_elements(group_candidates(recognize(read_dxf(p))), [], p)[0])
    assert els["C1"]["type"] == "column" and els["C1"]["b"] == 0.25
    assert els["F1"]["type"] == "footing" and els["F1"]["L"] == 2.0


def test_same_label_different_sizes_split(tmp_path):
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 5
    msp = doc.modelspace()
    rect(msp, 0, 0, 25, 50)
    text(msp, "C1", 5, 20)
    rect(msp, 500, 0, 30, 60)
    text(msp, "C1", 505, 20)
    p = str(tmp_path / "s.dxf")
    doc.saveas(p)
    els, warnings = groups_to_elements(group_candidates(recognize(read_dxf(p))), ["C1"], p)
    names = [e["name"] for e in els]
    assert len(set(names)) == 2 and "C1" not in names
    assert any("أبعاد مختلفة" in w for w in warnings)


def test_imported_elements_calculate(plan):
    els, _ = groups_to_elements(group_candidates(recognize(read_dxf(plan))), [], plan)
    res = run({"code": "ECP", "concrete_strength": 30, "fy": 400, "elements": els})
    c1 = next(e for e in res.elements if e.name == "C1")
    assert c1.qty("rc") == pytest.approx(6 * 0.25 * 0.5 * 3.0)   # الارتفاع الافتراضي 3 م


# ------------------------------------------------------------------ القالب وسطر الأوامر
def test_template_is_recognized(tmp_path):
    p = str(tmp_path / "t.dxf")
    write_template(p, "mm")
    d = read_dxf(p)
    assert {"S-COLUMN", "S-FOOTING", "S-BEAM", "S-SLAB"} <= set(d.layers)
    els = by_name(groups_to_elements(group_candidates(recognize(d)), [], p)[0])
    assert els["C1"]["count"] == 1 and els["C1"]["source"]["method"] == ["layer+text"]


def test_cli_scan_and_template(plan, tmp_path, capsys):
    out = tmp_path / "p.json"
    assert dxf_main(["scan", plan, "--to-project", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "C1" in printed and "30x70" in printed
    proj = json.loads(out.read_text(encoding="utf-8"))
    assert run(proj).steel_total > 0
    assert dxf_main(["template", str(tmp_path / "t.dxf")]) == 0
    assert dxf_main(["scan", str(tmp_path / "missing.dxf")]) == 1


def test_office_template_layer_names(tmp_path):
    """أسماء layers قوالب المكتب (S-COL, S-FNDN, ST-*) بتتعرف من غير ربط يدوي."""
    import ezdxf
    from takeoff.dxf import read_dxf, recognize
    doc = ezdxf.new(setup=False)
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    for layer, x, w, h in (("S-COL", 0, 400, 600), ("S-FNDN", 5000, 1800, 1800), ("ST-BEAM", 10000, 250, 5000)):
        msp.add_lwpolyline([(x, 0), (x + w, 0), (x + w, h), (x, h)], close=True, dxfattribs={"layer": layer})
    path = tmp_path / "ah.dxf"
    doc.saveas(path)
    kinds = sorted(c.kind for c in recognize(read_dxf(str(path))) if c.kind)
    assert kinds == ["beam", "column", "footing"]
