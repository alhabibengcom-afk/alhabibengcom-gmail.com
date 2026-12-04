"""النافذة الرئيسية: إعدادات المشروع، قائمة العناصر ومحرر العنصر، والنتايج لحظياً."""
from __future__ import annotations

import json
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QMessageBox, QPushButton, QScrollArea, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
    QTabWidget, QVBoxLayout, QWidget,
)

from ..elements import ELEMENT_TYPES
from ..excel import export_excel
from ..project import TakeoffResult, run
from ..storage import load_project, save_project
from .i18n import element_name, tr
from .schema import (
    DIAMETERS, ELEMENT_FIELDS, GROUPS, PROJECT_FIELDS, Field, duplicate_element, get_path, group_enabled,
    new_element, new_project, set_group, set_path,
)

ERROR_STYLE = "color: #C00000;"


class MainWindow(QMainWindow):
    def __init__(self, project: dict | None = None, path: str | None = None, lang: str = "ar"):
        super().__init__()
        self.project = project or new_project()
        self.path = path
        self.lang = lang
        self.dirty = False
        self.result: TakeoffResult | None = None
        self.error: str | None = None
        self.current = 0 if self.project["elements"] else -1
        self._timer = QTimer(self, singleShot=True, interval=250)
        self._timer.timeout.connect(self.recalculate)
        self.resize(1400, 820)
        self.build_ui()
        self.recalculate()

    # ================================================================ بناء الواجهة
    def t(self, key: str, **kw) -> str:
        return tr(key, self.lang, **kw)

    def build_ui(self) -> None:
        self.setLayoutDirection(Qt.RightToLeft if self.lang == "ar" else Qt.LeftToRight)
        self._build_actions()

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._settings_panel())
        splitter.addWidget(self._elements_panel())
        splitter.addWidget(self._results_panel())
        splitter.setSizes([330, 520, 550])
        self.setCentralWidget(splitter)
        self.refresh_element_list()
        self.update_title()

    def _build_actions(self) -> None:
        """شريط الأدوات بيتعمل مرة واحدة، وعند تغيير اللغة النصوص بس بتتغير."""
        if getattr(self, "_actions", None):
            for key, a in self._actions.items():
                a.setText(self.t(key))
            return
        tb = self.addToolBar("main")
        tb.setMovable(False)
        self._actions = {}
        for key, shortcut, slot in (
            ("new", QKeySequence.New, self.on_new),
            ("open", QKeySequence.Open, self.on_open),
            ("save", QKeySequence.Save, self.on_save),
            ("save_as", QKeySequence.SaveAs, self.on_save_as),
            ("export", "Ctrl+E", self.on_export),
            ("import_dxf", "Ctrl+I", self.on_import_dxf),
            ("import_office", "", self.on_import_office),
            ("import_ifc", "", self.on_import_ifc),
            ("dxf_template", "", self.on_dxf_template),
            ("slab_shop", "", self.on_slab_shop),
            ("assistant", "", self.on_assistant),
            ("language", "Ctrl+L", self.on_toggle_language),
        ):
            a = QAction(self.t(key), self)
            a.setShortcut(shortcut)
            a.triggered.connect(slot)
            tb.addAction(a)
            self._actions[key] = a

    # ---------------------------------------------------------------- الإعدادات
    def _settings_panel(self) -> QWidget:
        box = QGroupBox(self.t("settings"))
        form = QFormLayout(box)
        for f in PROJECT_FIELDS:
            w = self._make_editor(f, get_path(self.project, f.key, f.default),
                                  lambda v, f=f: self._set_project(f, v))
            form.addRow(self._label(f), w)
        note = QLabel(self.t("disclaimer"))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        form.addRow(note)
        return self._scroll(box)

    def _set_project(self, f: Field, v) -> None:
        set_path(self.project, f.key, v)
        if f.key == "name":
            self.update_title()
        self.changed()

    # ---------------------------------------------------------------- العناصر
    def _elements_panel(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(f"<b>{self.t('elements')}</b>"))

        btns = QHBoxLayout()
        add = QPushButton(self.t("add"))
        menu = QMenu(add)
        for kind in ELEMENT_TYPES:
            menu.addAction(element_name(kind, self.lang), lambda k=kind: self.add_element(k))
        add.setMenu(menu)
        self.btn_dup = QPushButton(self.t("duplicate"))
        self.btn_dup.clicked.connect(self.duplicate_current)
        self.btn_del = QPushButton(self.t("delete"))
        self.btn_del.clicked.connect(self.delete_current)
        for b in (add, self.btn_dup, self.btn_del):
            btns.addWidget(b)
        btns.addStretch()
        lay.addLayout(btns)

        self.list = QListWidget()
        self.list.setMaximumHeight(220)
        self.list.currentRowChanged.connect(self.on_select)
        lay.addWidget(self.list)

        self.editor_scroll = QScrollArea()
        self.editor_scroll.setWidgetResizable(True)
        lay.addWidget(self.editor_scroll, 1)
        return w

    def refresh_element_list(self) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for el in self.project["elements"]:
            text = f"{el.get('name', '')} — {element_name(el['type'], self.lang)} × {el.get('count', 1)}"
            QListWidgetItem(text, self.list)
        if self.current >= len(self.project["elements"]):
            self.current = len(self.project["elements"]) - 1
        self.list.setCurrentRow(self.current)
        self.list.blockSignals(False)
        has = self.current >= 0
        self.btn_dup.setEnabled(has)
        self.btn_del.setEnabled(has)
        self.build_editor()

    def _update_list_item(self) -> None:
        if 0 <= self.current < self.list.count():
            el = self.project["elements"][self.current]
            self.list.item(self.current).setText(
                f"{el.get('name', '')} — {element_name(el['type'], self.lang)} × {el.get('count', 1)}")

    def build_editor(self) -> None:
        box = QWidget()
        form = QFormLayout(box)
        if self.current < 0:
            form.addRow(QLabel(self.t("no_element")))
            self.editor_scroll.setWidget(box)
            return
        el = self.project["elements"][self.current]
        form.addRow(QLabel(f"<b>{element_name(el['type'], self.lang)}</b>"))

        name = QLineEdit(el.get("name", ""))
        name.setObjectName("element_name")
        name.editingFinished.connect(lambda: self.rename_current(name))
        form.addRow(self.t("element_name"), name)

        shown_groups = set()
        for f in ELEMENT_FIELDS[el["type"]]:
            if f.group:
                if f.group not in shown_groups:
                    shown_groups.add(f.group)
                    cb = QCheckBox(GROUPS[f.group][0 if self.lang == "ar" else 1])
                    cb.setObjectName(f"group_{f.group}")
                    cb.setChecked(group_enabled(el, f.group))
                    cb.toggled.connect(lambda on, g=f.group: self.toggle_group(g, on))
                    form.addRow(cb)
                if not group_enabled(el, f.group):
                    continue
            w = self._make_editor(f, get_path(el, f.key, f.default), lambda v, f=f: self._set_element(f, v))
            w.setObjectName(f"field_{f.key}")
            form.addRow(self._label(f), w)

        extra = el.get("extra_bars") or []
        if extra:
            form.addRow(QLabel(self.t("extra_bars", n=len(extra))))
        self.editor_scroll.setWidget(box)

    def _set_element(self, f: Field, v) -> None:
        el = self.project["elements"][self.current]
        set_path(el, f.key, v)
        if f.key == "count":
            self._update_list_item()
        self.changed()

    def toggle_group(self, group: str, on: bool) -> None:
        set_group(self.project["elements"][self.current], group, on)
        self.build_editor()
        self.changed()

    def rename_current(self, edit: QLineEdit) -> None:
        if self.current < 0:
            return
        el = self.project["elements"][self.current]
        new = edit.text().strip()
        others = [e.get("name") for i, e in enumerate(self.project["elements"]) if i != self.current]
        if not new or new in others:
            edit.setText(el.get("name", ""))
            return
        if new != el.get("name"):
            el["name"] = new
            self._update_list_item()
            self.changed()

    def names(self) -> list[str]:
        return [e.get("name", "") for e in self.project["elements"]]

    def add_element(self, kind: str) -> None:
        self.project["elements"].append(new_element(kind, self.names()))
        self.current = len(self.project["elements"]) - 1
        self.refresh_element_list()
        self.changed()

    def duplicate_current(self) -> None:
        if self.current < 0:
            return
        el = duplicate_element(self.project["elements"][self.current], self.names())
        self.project["elements"].insert(self.current + 1, el)
        self.current += 1
        self.refresh_element_list()
        self.changed()

    def delete_current(self) -> None:
        if self.current < 0:
            return
        del self.project["elements"][self.current]
        self.current = min(self.current, len(self.project["elements"]) - 1)
        self.refresh_element_list()
        self.changed()

    def on_select(self, row: int) -> None:
        self.current = row
        self.build_editor()

    # ---------------------------------------------------------------- النتايج
    def _results_panel(self) -> QWidget:
        self.tabs = QTabWidget()
        self.tbl_boq = self._table([self.t("item"), self.t("unit"), self.t("net"), self.t("gross")])
        self.tbl_dia = self._table([self.t("dia"), self.t("length"), self.t("weight")])
        self.tbl_el = self._table([self.t("element"), self.t("type"), self.t("count"), self.t("rc"),
                                   self.t("formwork"), self.t("steel"), self.t("ratio")])
        self.tabs.addTab(self.tbl_boq, self.t("boq"))
        self.tabs.addTab(self.tbl_dia, self.t("by_dia"))
        self.tabs.addTab(self.tbl_el, self.t("by_element"))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(self.tabs)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        return w

    @staticmethod
    def _table(headers: list[str]) -> QTableWidget:
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.verticalHeader().setVisible(False)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        return t

    @staticmethod
    def _fill(table: QTableWidget, rows: list[list], bold_last: bool = False) -> None:
        table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                if isinstance(v, float):
                    text = f"{v:,.3f}" if abs(v) < 10 else f"{v:,.2f}"
                else:
                    text = str(v)
                item = QTableWidgetItem(text)
                if not isinstance(v, str):
                    item.setTextAlignment(Qt.AlignCenter)
                if bold_last and r == len(rows) - 1:
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)
                    item.setBackground(QColor("#EEF3F8"))
                table.setItem(r, c, item)

    def changed(self) -> None:
        self.dirty = True
        self.update_title()
        self._timer.start()

    def recalculate(self) -> None:
        for t in (self.tbl_boq, self.tbl_dia, self.tbl_el):
            t.setRowCount(0)
        if not self.project["elements"]:
            self.result, self.error = None, None
            self.status.setStyleSheet("")
            self.status.setText(self.t("no_element"))
            return
        try:
            res = run(self.project)
        except ValueError as e:
            self.result, self.error = None, str(e)
            self.status.setStyleSheet(ERROR_STYLE)
            self.status.setText(self.t("error", e=e))
            return
        self.result, self.error = res, None

        self._fill(self.tbl_boq, [[l.item, l.unit, l.net, l.gross] for l in res.boq()])
        dia_rows = [[f"Ø{d:g}", v["length"], v["weight"]] for d, v in res.steel_by_dia().items()]
        dia_rows.append([self.t("total"), sum(v["length"] for v in res.steel_by_dia().values()), res.steel_total])
        self._fill(self.tbl_dia, dia_rows, bold_last=True)
        el_rows, tot = [], [0.0, 0.0, 0.0]
        for e in res.elements:
            rc, form = e.qty("rc"), e.qty("form") + e.qty("form_pc")
            kg = sum(b.weight for b in e.bars)
            el_rows.append([e.name, element_name(e.kind, self.lang), e.count, rc, form, kg, kg / rc if rc else 0.0])
            tot = [tot[0] + rc, tot[1] + form, tot[2] + kg]
        el_rows.append([self.t("total"), "", "", *tot, tot[2] / tot[0] if tot[0] else 0.0])
        self._fill(self.tbl_el, el_rows, bold_last=True)

        msg = self.t("ok", t=res.steel_total / 1000, c=sum(e.qty("rc") for e in res.elements))
        n_unv = sum(1 for r in res.rules.used.values() if not r.verified)
        if n_unv:
            msg += self.t("unverified", n=n_unv)
        self.status.setStyleSheet("")
        self.status.setText(msg)

    # ================================================================ محررات الحقول
    def _label(self, f: Field) -> str:
        text = f.ar if self.lang == "ar" else f.en
        return f"{text} ({f.unit})" if f.unit and f.kind not in ("float",) else text

    def _make_editor(self, f: Field, value, on_change) -> QWidget:
        if f.kind == "float":
            w = QDoubleSpinBox()
            w.setDecimals(f.decimals)
            w.setRange(f.minimum, f.maximum)
            w.setSingleStep(10 ** -f.decimals if f.decimals else 10 if f.unit == "mm" else 1)
            w.setSuffix(f" {f.unit}" if f.unit else "")
            w.setValue(float(value or 0))
            w.setKeyboardTracking(False)
            w.valueChanged.connect(on_change)
        elif f.kind == "int":
            w = QSpinBox()
            w.setRange(int(f.minimum), int(f.maximum))
            w.setValue(int(value or f.minimum))
            w.setKeyboardTracking(False)
            w.valueChanged.connect(on_change)
        elif f.kind == "dia":
            w = QComboBox()
            dias = list(DIAMETERS)
            if value is not None and int(value) not in dias:
                dias = sorted(dias + [int(value)])
            for d in dias:
                w.addItem(f"Ø{d}", d)
            w.setCurrentIndex(max(0, w.findData(int(value or f.default))))
            w.currentIndexChanged.connect(lambda _i, w=w: on_change(w.currentData()))
        elif f.kind == "bool":
            w = QCheckBox()
            w.setChecked(bool(value))
            w.toggled.connect(on_change)
        elif f.kind == "choice":
            w = QComboBox()
            for data, label in f.choices:
                w.addItem(label, data)
            w.setCurrentIndex(max(0, w.findData(value)))
            w.currentIndexChanged.connect(lambda _i, w=w: on_change(w.currentData()))
        else:
            w = QLineEdit(str(value or ""))
            w.editingFinished.connect(lambda w=w: on_change(w.text().strip()))
        if f.kind != "text":
            w.setObjectName(f"field_{f.key}")
        return w

    @staticmethod
    def _scroll(widget: QWidget) -> QScrollArea:
        s = QScrollArea()
        s.setWidgetResizable(True)
        s.setWidget(widget)
        return s

    # ================================================================ الملفات
    def update_title(self) -> None:
        name = self.project.get("name") or ""
        file = os.path.basename(self.path) if self.path else ""
        star = " *" if self.dirty else ""
        parts = [p for p in (name, file) if p]
        self.setWindowTitle(f"{' — '.join(parts)}{star} | {self.t('app_title')}")

    def maybe_save(self) -> bool:
        """يرجع True لو ينفع نكمل (اتحفظ أو المستخدم رفض الحفظ)."""
        if not self.dirty:
            return True
        ans = QMessageBox.question(self, self.t("unsaved_title"), self.t("unsaved_msg"),
                                   QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if ans == QMessageBox.Save:
            return self.on_save()
        return ans == QMessageBox.Discard

    def load(self, project: dict, path: str | None) -> None:
        self.project, self.path, self.dirty = project, path, False
        self.project.setdefault("elements", [])
        self.current = 0 if self.project["elements"] else -1
        self.build_ui()
        self.recalculate()

    def on_new(self) -> None:
        if self.maybe_save():
            self.load(new_project(), None)

    def on_open(self) -> None:
        if not self.maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(self, self.t("open"), "", self.t("open_filter"))
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        try:
            if path.lower().endswith(".json"):
                with open(path, encoding="utf-8") as f:
                    self.load(json.load(f), None)
            else:
                self.load(load_project(path), path)
        except (OSError, ValueError) as e:
            QMessageBox.critical(self, self.t("open"), self.t("error", e=e))

    def on_save(self) -> bool:
        if not self.path:
            return self.on_save_as()
        return self.save_to(self.path)

    def on_save_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(self, self.t("save_as"), self.default_filename(".takeoff"),
                                              self.t("save_filter"))
        if not path:
            return False
        if not path.lower().endswith(".takeoff"):
            path += ".takeoff"
        return self.save_to(path)

    def save_to(self, path: str) -> bool:
        try:
            save_project(path, self.project)
        except Exception as e:  # noqa: BLE001 — أي خطأ في الحفظ لازم يظهر للمستخدم
            QMessageBox.critical(self, self.t("save"), self.t("error", e=e))
            return False
        self.path, self.dirty = path, False
        self.update_title()
        self.statusBar().showMessage(self.t("saved", p=path), 5000)
        return True

    def default_filename(self, ext: str) -> str:
        name = (self.project.get("name") or "project").strip()
        safe = "".join(c for c in name if c not in '\\/:*?"<>|')
        base = os.path.dirname(self.path) if self.path else os.path.expanduser("~")
        return os.path.join(base, safe + ext)

    def on_export(self) -> None:
        self.recalculate()
        if self.result is None:
            QMessageBox.warning(self, self.t("export"), self.t("cannot_export"))
            return
        path, _ = QFileDialog.getSaveFileName(self, self.t("export"), self.default_filename(".xlsx"),
                                              self.t("excel_filter"))
        if path:
            self.export_to(path)

    def export_to(self, path: str) -> bool:
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            export_excel(self.result, path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, self.t("export"), self.t("error", e=e))
            return False
        self.statusBar().showMessage(self.t("exported", p=path), 5000)
        return True

    def on_import_dxf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.t("import_dxf"), "", self.t("dxf_filter"))
        if not path:
            return
        from .dxf_dialog import DxfImportDialog
        try:
            dlg = DxfImportDialog(path, self.names(), self.lang, self)
        except ValueError as e:
            QMessageBox.critical(self, self.t("import_dxf"), self.t("error", e=e))
            return
        if dlg.exec():
            self.import_elements(dlg.elements())

    def on_import_office(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, self.t("import_office"), "", self.t("dxf_filter"))
        if not paths:
            return
        from ..dxf.office import office_to_elements, read_office_set
        try:
            elements, warnings = office_to_elements(read_office_set(paths), self.names())
        except (ValueError, OSError) as e:
            QMessageBox.critical(self, self.t("import_office"), self.t("error", e=e))
            return
        if not elements:
            QMessageBox.warning(self, self.t("import_office"), self.t("office_none"))
            return
        self.import_elements(elements)
        if warnings:
            QMessageBox.information(self, self.t("import_office"),
                                    self.t("office_notes") + "\n\n• " + "\n• ".join(warnings))

    def on_import_ifc(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.t("import_ifc"), "", self.t("ifc_filter"))
        if path:
            self.import_ifc_path(path)

    def import_ifc_path(self, path: str) -> bool:
        try:
            from ..ifc import ifc_to_elements, read_ifc
            members, warnings = read_ifc(path)
            elements, w2 = ifc_to_elements(members, self.names())
        except ImportError:
            QMessageBox.critical(self, self.t("import_ifc"), self.t("ifc_missing"))
            return False
        except (OSError, RuntimeError, ValueError) as e:
            QMessageBox.critical(self, self.t("import_ifc"), self.t("error", e=e))
            return False
        if not elements:
            QMessageBox.warning(self, self.t("import_ifc"), self.t("ifc_none"))
            return False
        self.import_elements(elements)
        self.statusBar().showMessage(self.t("dxf_added", n=len(elements)) + " — " + " | ".join(warnings + w2), 15000)
        return True

    def on_slab_shop(self) -> None:
        from .tools_dialogs import SlabShopDialog
        SlabShopDialog(self.lang, self.project.get("code", ""), float(self.project.get("concrete_strength") or 35),
                       float(self.project.get("fy") or 0), self).exec()

    def on_assistant(self) -> None:
        self.recalculate()
        if self.result is None:
            QMessageBox.warning(self, self.t("assistant"), self.t("ai_no_result"))
            return
        from ..assistant import project_context
        from .tools_dialogs import AssistantDialog
        AssistantDialog(project_context(self.result), self.lang, self).exec()

    def import_elements(self, elements: list[dict]) -> None:
        if not elements:
            return
        self.project["elements"].extend(elements)
        self.current = len(self.project["elements"]) - len(elements)
        self.refresh_element_list()
        self.changed()
        self.statusBar().showMessage(self.t("dxf_added", n=len(elements)), 8000)

    def on_dxf_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, self.t("dxf_template"),
                                              os.path.join(os.path.expanduser("~"), "takeoff-template.dxf"),
                                              self.t("dxf_filter"))
        if not path:
            return
        from ..dxf.template import write_template
        try:
            write_template(path if path.lower().endswith(".dxf") else path + ".dxf")
        except (OSError, ValueError) as e:
            QMessageBox.critical(self, self.t("dxf_template"), self.t("error", e=e))
            return
        self.statusBar().showMessage(self.t("saved", p=path), 5000)

    def on_toggle_language(self) -> None:
        self.lang = "en" if self.lang == "ar" else "ar"
        self.build_ui()
        self.recalculate()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.maybe_save():
            event.accept()
        else:
            event.ignore()
