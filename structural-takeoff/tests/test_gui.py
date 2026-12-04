"""اختبارات الواجهة من غير شاشة (QT_QPA_PLATFORM=offscreen)."""
import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from openpyxl import load_workbook  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox  # noqa: E402

from takeoff import load_project, run  # noqa: E402
from takeoff.gui.main_window import MainWindow  # noqa: E402
from takeoff.gui.schema import (  # noqa: E402
    ELEMENT_FIELDS, duplicate_element, get_path, new_element, new_project, set_group, set_path,
)

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app):
    w = MainWindow()
    yield w
    w.dirty = False
    w.close()


def field(win, key, cls):
    w = win.editor_scroll.widget().findChild(cls, f"field_{key}")
    assert w is not None, key
    return w


# ------------------------------------------------------------------ schema (من غير Qt)
def test_paths():
    d = {}
    set_path(d, "bottom.dia_x", 16)
    assert d == {"bottom": {"dia_x": 16}}
    assert get_path(d, "bottom.dia_x") == 16
    assert get_path(d, "top.dia_x", 12) == 12


@pytest.mark.parametrize("kind", list(ELEMENT_FIELDS))
def test_new_element_defaults_are_valid(kind):
    p = new_project()
    p["elements"].append(new_element(kind, []))
    res = run(p)
    assert res.steel_total > 0
    assert res.elements[0].qty("rc") > 0


def test_unique_names_and_duplicate():
    a = new_element("footing", [])
    b = new_element("footing", [a["name"]])
    assert (a["name"], b["name"]) == ("F1", "F2")
    c = duplicate_element(b, ["F1", "F2"])
    assert c["name"] == "F3" and c["L"] == b["L"] and c["bottom"] is not b["bottom"]


def test_groups():
    el = new_element("footing", [])
    assert "top" not in el
    set_group(el, "top", True)
    assert el["top"] == {"dia_x": 12, "s_x": 200, "dia_y": 12, "s_y": 200}
    set_group(el, "top", False)
    assert "top" not in el
    assert "top" in new_element("beam", [])   # الكمرة بيبقى فيها حديد علوي من الأول


# ------------------------------------------------------------------ الواجهة
def test_add_edit_and_recalculate(win):
    assert win.result is None
    win.add_element("footing")
    win.recalculate()
    before = win.result.steel_total
    assert win.list.count() == 1

    field(win, "L", QDoubleSpinBox).setValue(3.0)
    field(win, "bottom.dia_x", QComboBox).setCurrentIndex(
        field(win, "bottom.dia_x", QComboBox).findData(20))
    win.recalculate()
    el = win.project["elements"][0]
    assert el["L"] == 3.0 and el["bottom"]["dia_x"] == 20
    assert win.result.steel_total > before
    assert win.dirty
    assert win.tbl_boq.rowCount() == len(win.result.boq())


def test_count_updates_list_and_totals(win):
    win.add_element("column")
    win.recalculate()
    one = win.result.steel_total
    field(win, "count", QSpinBox).setValue(3)
    win.recalculate()
    assert win.result.steel_total == pytest.approx(3 * one)
    assert "× 3" in win.list.item(0).text()


def test_group_checkbox_adds_top_mesh(win):
    win.add_element("slab")
    win.recalculate()
    n = len(win.result.bars)
    cb = win.editor_scroll.widget().findChild(QCheckBox, "group_top")
    cb.setChecked(True)
    win.recalculate()
    assert "top" in win.project["elements"][0]
    assert len(win.result.bars) == n + 2
    field(win, "top.dia_x", QComboBox)   # الحقول ظهرت


def test_rename_rejects_duplicates(win):
    win.add_element("beam")
    win.add_element("beam")
    edit = win.editor_scroll.widget().findChild(QLineEdit, "element_name")
    edit.setText("B1")
    win.rename_current(edit)
    assert win.project["elements"][1]["name"] == "B2"
    edit.setText("كمرة السلم")
    win.rename_current(edit)
    assert win.project["elements"][1]["name"] == "كمرة السلم"


def test_duplicate_and_delete(win):
    win.add_element("footing")
    win.duplicate_current()
    assert win.names() == ["F1", "F2"] and win.current == 1
    win.delete_current()
    assert win.names() == ["F1"] and win.current == 0
    win.delete_current()
    assert win.current == -1 and not win.btn_del.isEnabled()


def test_error_shown_not_raised(win):
    win.add_element("beam")
    field(win, "slab_thickness", QDoubleSpinBox).setValue(0.9)
    win.recalculate()
    assert win.result is None and "سمك البلاطة" in win.status.text()


def test_settings_change_code(win):
    win.add_element("beam")
    win.recalculate()
    combo = win.centralWidget().findChild(QComboBox, "field_code")
    combo.setCurrentIndex(combo.findData("ACI"))
    win.recalculate()
    assert win.project["code"] == "ACI"
    assert win.result.rules.name == "ACI 318-19"


def test_language_toggle_keeps_project(win):
    win.add_element("slab")
    win.on_toggle_language()
    assert win.lang == "en" and win.layoutDirection().name == "LeftToRight"
    assert "Solid slab" in win.list.item(0).text()
    win.on_toggle_language()
    assert win.layoutDirection().name == "RightToLeft"
    assert len(win.findChildren(QtWidgets.QToolBar)) == 1


def test_open_example_save_and_export(win, tmp_path):
    win.open_path(str(EXAMPLES / "villa.json"))
    assert win.list.count() == 7 and win.path is None
    expected = run(json.loads((EXAMPLES / "villa.json").read_text(encoding="utf-8"))).steel_total
    assert win.result.steel_total == pytest.approx(expected)

    db = str(tmp_path / "villa.takeoff")
    assert win.save_to(db) and not win.dirty and win.path == db
    assert load_project(db)["name"] == "فيلا سكنية — مثال"

    xlsx = tmp_path / "villa"
    assert win.export_to(str(xlsx))
    wb = load_workbook(str(xlsx) + ".xlsx")
    assert "تفريد الحديد" in wb.sheetnames

    win2 = MainWindow()
    win2.open_path(db)
    assert win2.result.steel_total == pytest.approx(expected)
    win2.close()


# ------------------------------------------------------------------ استيراد DXF
from dxf_fixtures import build_plan  # noqa: E402
from takeoff.gui.dxf_dialog import DxfImportDialog  # noqa: E402


@pytest.fixture
def dlg(app, tmp_path):
    d = DxfImportDialog(build_plan(str(tmp_path / "plan.dxf")), [], "ar")
    yield d
    d.close()


def test_dxf_dialog_auto_recognition(dlg):
    names = {e["name"]: e for e in dlg.elements()}
    assert names["C1"]["count"] == 6 and names["F1"]["count"] == 2
    assert dlg.tbl_groups.rowCount() == len(names)
    assert dlg.tbl_layers.rowCount() == 4            # 0, FRAME, S-FOOTING, STR
    assert "30x70" in dlg.info.text()


def test_dxf_dialog_layer_map_and_text_toggle(dlg):
    dlg.use_text.setChecked(False)
    dlg.set_layer_kind("STR", "column")               # بيشغّل التعرف تاني
    kinds = {e["name"]: e["count"] for e in dlg.elements()}
    assert kinds.get("C?25x50") == 1 and "C1" not in kinds


def test_dxf_dialog_manual_survives_rerun(dlg):
    frame = next(c.rect.id for c in dlg.cands if c.rect.layer == "FRAME")
    dlg.select_ids({frame})
    assert dlg.selected_ids() == {frame}
    assert dlg.assign_selected("slab", "S1") == 1
    dlg.run_recognition()
    assert any(e["name"] == "S1" and e["source"]["method"] == ["manual"] for e in dlg.elements())
    dlg.select_ids({frame})
    dlg.assign_selected(None, None)
    assert not any(e["name"] == "S1" for e in dlg.elements())


def test_dxf_dialog_units_change(dlg):
    dlg.units.setCurrentIndex(dlg.units.findData("mm"))
    # بالمليمتر الأعمدة 25×50 مم أصغر من أقل ضلع (5 سم) فبتتشال، والكتابة C1 ما تروحش لإطار اللوحة
    assert not any(e["name"] == "C1" for e in dlg.elements())
    assert all(e["type"] != "column" for e in dlg.elements())
    dlg.units.setCurrentIndex(dlg.units.findData("cm"))
    assert next(e for e in dlg.elements() if e["name"] == "C1")["b"] == pytest.approx(0.25)


def test_import_elements_into_window(win, dlg):
    win.add_element("column")                         # C1 موجود قبل كده في المشروع
    dlg2 = DxfImportDialog(dlg.path, win.names(), "ar")
    win.import_elements(dlg2.elements())
    names = win.names()
    assert len(names) == len(set(names))
    win.recalculate()
    assert win.result is not None and win.result.steel_total > 0
    assert win.list.count() == len(names)
    dlg2.close()


def test_office_pt_slab_survives_editor(win):
    """بلاطة من لوحات المكتب (مساحة + كابلات بالطول) تفضل زي ما هي بعد ما تتفتح في المحرر."""
    el = new_element("pt_slab", [])
    for k in ("lx", "ly", "tendons_x", "tendons_y", "anchor_zone", "bottom"):
        el.pop(k, None)
    el.update({"name": "بلاطة T-1", "area": 198.0, "perimeter": 66.0, "thickness": 0.22,
               "drops": [{"lx": 3, "ly": 3, "thickness": 0.45}],
               "tendons": [{"id": "X-01", "length": 20, "strands": 3, "live_ends": 1}], "chairs": 19})
    win.import_elements([el])
    win.list.setCurrentRow(0)
    win.recalculate()
    assert win.error is None, win.error
    e = win.result.elements[0]
    assert e.qty("rc") == pytest.approx(198 * 0.22 + 9 * 0.23) and e.qty("chairs") == 19
    assert win.project["elements"][0]["tendons"][0]["id"] == "X-01"


def test_slab_shop_dialog(app, tmp_path):
    import ezdxf
    from takeoff.gui.tools_dialogs import SlabShopDialog
    doc = ezdxf.new(setup=False)
    pts = [(0, 0), (10, 0), (10, 6), (0, 6)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        doc.modelspace().add_line(a, b, dxfattribs={"layer": "S-SLAB-EDGE"})
    src = tmp_path / "S-01.dxf"
    doc.saveas(src)
    d = SlabShopDialog("ar", "ECP", 30, 400)
    d.files.addItem(str(src))
    d.layers.setCurrentIndex(d.layers.findData("B"))
    r = d.run_to(str(tmp_path / "out.dxf"))
    assert r.code_name == "ECP 203-2020" and len(r.items) == 2
    assert (tmp_path / "out.dxf").exists() and (tmp_path / "out-BBS.xlsx").exists()


def test_assistant_dialog_runs_in_background(app):
    from takeoff.gui.tools_dialogs import AssistantDialog
    d = AssistantDialog("ctx", "ar")
    d.host.setText("http://8.8.8.8:11434")       # مرفوض قبل أي اتصال
    d.question.setText("سؤال")
    d.ask()
    assert not d.ask_btn.isEnabled()
    d.thread.wait(5000)
    app.processEvents()
    assert d.ask_btn.isEnabled() and "سيرفر المكتب الداخلي" in d.answer.toPlainText()


def test_toolbar_has_new_tools(win):
    assert {"slab_shop", "assistant"} <= set(win._actions)
