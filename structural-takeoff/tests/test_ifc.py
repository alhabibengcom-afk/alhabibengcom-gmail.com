"""قراءة IFC — موديل صغير بالمليمتر بيتعمل بـ ifcopenshell، والأبعاد محسوبة يدوياً بالمتر."""
import pytest

ifcopenshell = pytest.importorskip("ifcopenshell")
import ifcopenshell.api as api  # noqa: E402

from takeoff.ifc import ifc_to_elements, main, read_ifc  # noqa: E402
from takeoff.project import run  # noqa: E402


def _model(path):
    f = api.run("project.create_file", version="IFC4")
    api.run("root.create_entity", f, ifc_class="IfcProject", name="P")
    api.run("unit.assign_unit", f, length={"is_metric": True, "raw": "MILLIMETERS"})
    ctx = api.run("context.add_context", f, context_type="Model")
    body = api.run("context.add_context", f, context_type="Model", context_identifier="Body",
                   target_view="MODEL_VIEW", parent=ctx)

    def put(cls, name, rep):
        e = api.run("root.create_entity", f, ifc_class=cls, name=name)
        api.run("geometry.assign_representation", f, product=e, representation=rep)

    def rect(x, y, depth):       # x, y بالمليمتر (وحدة الملف)، depth بالمتر
        prof = f.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=x, YDim=y)
        return api.run("geometry.add_profile_representation", f, context=body, profile=prof, depth=depth)

    for i in range(3):
        put("IfcColumn", f"C{i}", rect(500, 300, 3.0))
    put("IfcColumn", "C9", rect(600, 300, 3.0))
    put("IfcBeam", "B1", rect(250, 600, 5.0))
    put("IfcFooting", "F1", rect(2000, 1500, 0.6))
    put("IfcWall", "W1", api.run("geometry.add_wall_representation", f, context=body, length=4.0, height=3.0,
                                 thickness=0.25))
    # بلاطة على شكل L: 6×4 ناقص 2×2 → مساحة 20 م²، محيط 20 م
    put("IfcSlab", "S1", api.run("geometry.add_slab_representation", f, context=body, depth=0.2,
                                 polyline=[(0, 0), (6, 0), (6, 2), (4, 2), (4, 4), (0, 4)]))
    f.write(str(path))


def test_read_and_group(tmp_path):
    p = tmp_path / "m.ifc"
    _model(p)
    members, warnings = read_ifc(str(p))
    assert sorted(m.kind for m in members) == ["beam", "column", "column", "column", "column", "footing", "slab",
                                               "wall"]
    els, _ = ifc_to_elements(members, [])
    by = {e["name"]: e for e in els}
    c = by["C 30×50 H3.00"]
    assert c["count"] == 3 and (c["b"], c["t"], c["height"]) == (0.3, 0.5, 3.0)
    assert by["C 30×60 H3.00"]["count"] == 1
    b = by["B 25×60 L5.00"]
    assert (b["b"], b["h"], b["length"]) == (0.25, 0.6, 5.0)
    f = by["F 150×200"]
    assert (f["B"], f["L"], f["H"]) == (1.5, 2.0, 0.6)
    w = by["W 25×300 L4.00"]
    assert (w["thickness"], w["length"], w["height"]) == (0.25, 4.0, 3.0)
    s = by["S1"]
    assert s["area"] == pytest.approx(20) and s["perimeter"] == pytest.approx(20) and s["thickness"] == 0.2
    assert (s["lx"], s["ly"]) == (6.0, 4.0)
    res = run({"code": "ECP", "concrete_strength": 30, "fy": 400, "elements": els})
    slab = next(e for e in res.elements if e.name == "S1")
    assert slab.qty("rc") == pytest.approx(20 * 0.2)
    col = next(e for e in res.elements if e.name == "C 30×50 H3.00")
    assert col.qty("rc") == pytest.approx(3 * 0.3 * 0.5 * 3.0)


def test_ifc_cli(tmp_path, capsys):
    p, out = tmp_path / "m.ifc", tmp_path / "p.json"
    _model(p)
    assert main([str(p), "--to-project", str(out)]) == 0
    assert "column 4" in capsys.readouterr().out and out.exists()


def test_gui_import_ifc(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from takeoff.gui.main_window import MainWindow
    QApplication.instance() or QApplication([])
    p = tmp_path / "m.ifc"
    _model(p)
    w = MainWindow()
    assert w.import_ifc_path(str(p)) and len(w.project["elements"]) == 6
    w.recalculate()
    assert w.result is not None, w.error
