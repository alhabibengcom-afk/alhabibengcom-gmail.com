"""شاشة استيراد DXF: عرض الرسمة، ربط الـ layers، التعرف من الكتابة، والتحديد اليدوي."""
from __future__ import annotations

import os

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGraphicsPathItem,
    QGraphicsPolygonItem, QGraphicsScene, QGraphicsView, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..dxf.reader import UNIT_SCALES, Drawing, read_dxf
from ..dxf.recognize import (
    DEFAULT_LAYER_MAP, Candidate, assign_manual, group_candidates, groups_to_elements, recognize, summary,
)
from .i18n import element_name, tr

KIND_COLORS = {"column": "#D62728", "footing": "#2CA02C", "beam": "#1F77B4", "slab": "#9467BD"}
KINDS = ["column", "footing", "beam", "slab"]
DIM_KEYS = {"column": ("b", "t"), "footing": ("B", "L"), "beam": ("b", "length"), "slab": ("ly", "lx")}


class PlanView(QGraphicsView):
    def __init__(self, scene: QGraphicsScene):
        super().__init__(scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setBackgroundBrush(QColor("#1E1E1E"))
        self.scale(1, -1)   # محور Y في الرسمة لفوق

    def wheelEvent(self, event):  # noqa: N802
        f = 1.25 if event.angleDelta().y() > 0 else 0.8
        self.scale(f, f)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.fit()

    def fit(self) -> None:
        r = self.scene().itemsBoundingRect()
        if not r.isEmpty():
            self.fitInView(r.adjusted(-r.width() * 0.03, -r.height() * 0.03, r.width() * 0.03, r.height() * 0.03),
                           Qt.KeepAspectRatio)


class DxfImportDialog(QDialog):
    def __init__(self, path: str, existing_names: list[str], lang: str = "ar", parent=None, units: str | None = None):
        super().__init__(parent)
        self.path, self.lang, self.existing = path, lang, list(existing_names)
        self.manual: dict[str, tuple[str | None, str | None]] = {}
        self.drawing: Drawing = read_dxf(path, units)
        self.cands: list[Candidate] = []
        self.items: dict[str, QGraphicsPolygonItem] = {}
        self.result_elements: list[dict] = []
        self.warnings: list[str] = []

        self.setWindowTitle(f"{self.t('dxf_title')} — {os.path.basename(path)}")
        self.setLayoutDirection(Qt.RightToLeft if lang == "ar" else Qt.LeftToRight)
        self.resize(1400, 850)
        self._build()
        self.load_layers()
        self.run_recognition()
        self.view.fit()

    def t(self, key: str, **kw) -> str:
        return tr(key, self.lang, **kw)

    def kind_label(self, kind: str | None) -> str:
        return element_name(kind, self.lang) if kind else "—"

    # ================================================================ الواجهة
    def _build(self) -> None:
        self.scene = QGraphicsScene(self)
        self.view = PlanView(self.scene)
        self.view.setLayoutDirection(Qt.LeftToRight)
        self.scene.selectionChanged.connect(self.on_selection)

        side = QWidget()
        lay = QVBoxLayout(side)

        top = QFormLayout()
        self.units = QComboBox()
        for u in UNIT_SCALES:
            self.units.addItem(u, u)
        self.units.setCurrentIndex(self.units.findData(self.drawing.units))
        self.units.currentIndexChanged.connect(self.on_units)
        top.addRow(self.t("dxf_units"), self.units)
        lay.addLayout(top)

        # الطريقة 1: الـ layers
        g1 = QGroupBox(self.t("dxf_m_layers"))
        v1 = QVBoxLayout(g1)
        self.tbl_layers = QTableWidget(0, 3)
        self.tbl_layers.setHorizontalHeaderLabels([self.t("dxf_layer"), self.t("dxf_rects"), self.t("type")])
        self.tbl_layers.verticalHeader().setVisible(False)
        self.tbl_layers.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_layers.setMaximumHeight(170)
        v1.addWidget(self.tbl_layers)
        lay.addWidget(g1)

        # الطريقة 2: الكتابة
        g2 = QGroupBox(self.t("dxf_m_text"))
        v2 = QVBoxLayout(g2)
        self.use_text = QCheckBox(self.t("dxf_use_text"))
        self.use_text.setChecked(True)
        v2.addWidget(self.use_text)
        rerun = QPushButton(self.t("dxf_rerun"))
        rerun.clicked.connect(self.run_recognition)
        v2.addWidget(rerun)
        lay.addWidget(g2)

        # الطريقة 3: يدوي
        g3 = QGroupBox(self.t("dxf_m_manual"))
        f3 = QFormLayout(g3)
        self.sel_label = QLabel()
        f3.addRow(self.sel_label)
        self.man_kind = QComboBox()
        for k in KINDS:
            self.man_kind.addItem(self.kind_label(k), k)
        self.man_name = QLineEdit()
        self.man_name.setPlaceholderText("C1")
        f3.addRow(self.t("type"), self.man_kind)
        f3.addRow(self.t("element_name"), self.man_name)
        row = QHBoxLayout()
        b_assign = QPushButton(self.t("dxf_assign"))
        b_assign.clicked.connect(lambda: self.assign_selected(self.man_kind.currentData(), self.man_name.text()))
        b_clear = QPushButton(self.t("dxf_unassign"))
        b_clear.clicked.connect(lambda: self.assign_selected(None, None))
        row.addWidget(b_assign)
        row.addWidget(b_clear)
        f3.addRow(row)
        lay.addWidget(g3)

        # النتيجة
        lay.addWidget(QLabel(f"<b>{self.t('dxf_found')}</b>"))
        self.tbl_groups = QTableWidget(0, 5)
        self.tbl_groups.setHorizontalHeaderLabels([self.t("element"), self.t("type"), self.t("count"),
                                                   self.t("dxf_dims"), self.t("dxf_method")])
        self.tbl_groups.verticalHeader().setVisible(False)
        self.tbl_groups.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_groups.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_groups.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_groups.itemSelectionChanged.connect(self.on_group_selected)
        lay.addWidget(self.tbl_groups, 1)
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        hint = QLabel(self.t("dxf_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #666;")
        lay.addWidget(hint)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(self.t("dxf_add"))
        buttons.button(QDialogButtonBox.Cancel).setText(self.t("cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.view)
        split.addWidget(side)
        split.setSizes([900, 500])
        outer = QVBoxLayout(self)
        outer.addWidget(split)

    # ================================================================ الرسم
    def draw(self) -> None:
        self.scene.blockSignals(True)
        self.scene.clear()
        self.items.clear()
        path = QPainterPath()
        for x0, y0, x1, y1 in self.drawing.segments:
            path.moveTo(x0, y0)
            path.lineTo(x1, y1)
        bg = QGraphicsPathItem(path)
        pen = QPen(QColor("#8A8A8A"))
        pen.setCosmetic(True)
        bg.setPen(pen)
        bg.setZValue(0)
        self.scene.addItem(bg)
        for c in self.cands:
            item = QGraphicsPolygonItem(QPolygonF([QPointF(x, y) for x, y in c.rect.points]))
            item.setFlag(QGraphicsPolygonItem.ItemIsSelectable, True)
            item.setData(0, c.rect.id)
            item.setZValue(1)
            self.items[c.rect.id] = item
            self.scene.addItem(item)
            self.style_item(c)
        self.scene.blockSignals(False)

    def style_item(self, c: Candidate) -> None:
        item = self.items[c.rect.id]
        if c.kind:
            col = QColor(KIND_COLORS[c.kind])
            pen = QPen(col, 2)
            fill = QColor(col)
            fill.setAlpha(90)
        else:
            pen = QPen(QColor("#BBBBBB"), 1, Qt.DashLine)
            fill = QColor(0, 0, 0, 0)
        pen.setCosmetic(True)
        item.setPen(pen)
        item.setBrush(QBrush(fill))
        tip = f"{self.kind_label(c.kind)} {c.label or ''} — {c.rect.short * 100:.0f}×{c.rect.long * 100:.0f} cm" \
              f" — layer: {c.rect.layer}"
        item.setToolTip(tip)

    # ================================================================ الطرق التلاتة
    def load_layers(self) -> None:
        counts: dict[str, int] = {}
        for r in self.drawing.rects:
            counts[r.layer] = counts.get(r.layer, 0) + 1
        prev = self.layer_map() if self.tbl_layers.rowCount() else {}
        defaults = {k.upper(): v for k, v in DEFAULT_LAYER_MAP.items()}
        self.tbl_layers.setRowCount(len(counts))
        for row, (layer, n) in enumerate(sorted(counts.items())):
            self.tbl_layers.setItem(row, 0, QTableWidgetItem(layer))
            self.tbl_layers.setItem(row, 1, QTableWidgetItem(str(n)))
            combo = QComboBox()
            combo.addItem("—", None)
            for k in KINDS:
                combo.addItem(self.kind_label(k), k)
            kind = prev.get(layer, defaults.get(layer.upper()))
            combo.setCurrentIndex(max(0, combo.findData(kind)))
            combo.currentIndexChanged.connect(self.run_recognition)
            self.tbl_layers.setCellWidget(row, 2, combo)

    def layer_map(self) -> dict[str, str]:
        out = {}
        for row in range(self.tbl_layers.rowCount()):
            kind = self.tbl_layers.cellWidget(row, 2).currentData()
            if kind:
                out[self.tbl_layers.item(row, 0).text()] = kind
        return out

    def set_layer_kind(self, layer: str, kind: str | None) -> None:
        for row in range(self.tbl_layers.rowCount()):
            if self.tbl_layers.item(row, 0).text() == layer:
                combo = self.tbl_layers.cellWidget(row, 2)
                combo.setCurrentIndex(combo.findData(kind))

    def run_recognition(self) -> None:
        self.cands = recognize(self.drawing, self.layer_map(), use_text=self.use_text.isChecked())
        for rid, (kind, label) in self.manual.items():
            assign_manual(self.cands, {rid}, kind, label)
        self.draw()
        self.refresh_groups()
        self.on_selection()

    def on_units(self) -> None:
        units = self.units.currentData()
        if units == self.drawing.units:
            return
        self.drawing = read_dxf(self.path, units)
        self.run_recognition()
        self.view.fit()

    def selected_ids(self) -> set[str]:
        return {it.data(0) for it in self.scene.selectedItems() if it.data(0)}

    def select_ids(self, ids: set[str]) -> None:
        self.scene.clearSelection()
        for rid in ids:
            if rid in self.items:
                self.items[rid].setSelected(True)

    def on_selection(self) -> None:
        self.sel_label.setText(self.t("dxf_selected", n=len(self.selected_ids())))

    def assign_selected(self, kind: str | None, label: str | None) -> int:
        ids = self.selected_ids()
        for rid in ids:
            self.manual[rid] = (kind, label)
        n = assign_manual(self.cands, ids, kind, label)
        for c in self.cands:
            if c.rect.id in ids:
                self.style_item(c)
        self.refresh_groups()
        return n

    # ================================================================ النتيجة
    def refresh_groups(self) -> None:
        self.groups = group_candidates(self.cands)
        self.result_elements, self.warnings = groups_to_elements(self.groups, self.existing, self.path)
        self.tbl_groups.setRowCount(len(self.result_elements))
        for row, (g, el) in enumerate(zip(self.groups, self.result_elements)):
            a, b = DIM_KEYS[el["type"]]
            dims = f"{el[a] * 100:.0f} × {el[b] * 100:.0f} cm"
            methods = ", ".join(self.t(f"src_{m}") for m in el["source"]["method"])
            for col, v in enumerate((el["name"], self.kind_label(el["type"]), str(el["count"]), dims, methods)):
                item = QTableWidgetItem(v)
                if col == 0:
                    item.setForeground(QColor(KIND_COLORS[el["type"]]))
                self.tbl_groups.setItem(row, col, item)
        st = summary(self.cands)
        msg = self.t("dxf_summary", total=st["total"], assigned=st["assigned"], layer=st["layer"],
                     text=st["text"], both=st["layer+text"], manual=st["manual"], units=self.drawing.units)
        notes = self.drawing.warnings + self.warnings
        if notes:
            msg += "<br>" + "<br>".join(f"⚠️ {w}" for w in notes)
        self.info.setText(msg)

    def on_group_selected(self) -> None:
        rows = {i.row() for i in self.tbl_groups.selectedItems()}
        ids = set()
        for r in rows:
            ids |= {m.rect.id for m in self.groups[r].members}
        self.select_ids(ids)
        if ids:
            rect = None
            for rid in ids:
                br = self.items[rid].sceneBoundingRect()
                rect = br if rect is None else rect.united(br)
            self.view.ensureVisible(rect)

    def elements(self) -> list[dict]:
        return list(self.result_elements)
