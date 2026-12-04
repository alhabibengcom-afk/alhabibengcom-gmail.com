"""شاشتين: لوحة تسليح البلاطة + BBS، والمساعد الذكي على سيرفر المكتب."""
from __future__ import annotations

import os

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QMessageBox, QPushButton, QTextBrowser, QVBoxLayout,
)

from .i18n import tr


class SlabShopDialog(QDialog):
    """اختيار لوحات المكتب وإعدادات الشبكة، وبعدين DXF + Excel."""

    def __init__(self, lang: str, code: str = "", fc: float = 35, fy: float = 0, parent=None):
        super().__init__(parent)
        self.lang, self.result = lang, None
        self.setWindowTitle(tr("slab_shop", lang))
        lay = QVBoxLayout(self)
        self.files = QListWidget()
        add = QPushButton(tr("shop_add_files", lang))
        add.clicked.connect(self._add_files)
        lay.addWidget(QLabel(tr("shop_files", lang)))
        lay.addWidget(self.files)
        lay.addWidget(add)
        form = QFormLayout()
        self.mesh = QLineEdit("T10@300")
        self.cover, self.lap = self._spin(25, 10, 100, 0, " mm"), self._spin(0.5, 0.2, 3, 2, " m")
        self.layers = QComboBox()
        for k in ("BT", "B", "T"):
            self.layers.addItem(tr(f"shop_layers_{k}", lang), k)
        self.code = QComboBox()
        self.code.addItem(tr("shop_code_auto", lang), "")
        self.code.addItem("ECP 203-2020", "ECP")
        self.code.addItem("ACI 318-19", "ACI")
        self.code.setCurrentIndex(max(self.code.findData(code), 0))
        self.fc = self._spin(fc or 35, 15, 100, 1, " N/mm²")
        self.fy = self._spin(fy or 0, 0, 700, 0, " N/mm²")
        self.fy.setSpecialValueText(tr("shop_auto", lang))
        for key, w in (("shop_mesh", self.mesh), ("shop_cover", self.cover), ("shop_lap", self.lap),
                       ("shop_layers", self.layers), ("shop_code", self.code), ("shop_fc", self.fc),
                       ("shop_fy", self.fy)):
            form.addRow(tr(key, lang), w)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._run)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    @staticmethod
    def _spin(v, lo, hi, dec, suffix):
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(dec)
        s.setSuffix(suffix)
        s.setValue(v)
        return s

    def _add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("slab_shop", self.lang), "", tr("dxf_filter", self.lang))
        self.files.addItems(paths)

    def paths(self) -> list[str]:
        return [self.files.item(i).text() for i in range(self.files.count())]

    def run_to(self, out_dxf: str):
        from ..shop.run import slab_shop
        return slab_shop(self.paths(), out_dxf, os.path.splitext(out_dxf)[0] + "-BBS.xlsx", self.mesh.text(),
                         self.cover.value(), self.lap.value(), layers=self.layers.currentData(),
                         code=self.code.currentData() or None, fc=self.fc.value(), fy=self.fy.value() or None)

    def _run(self):
        if not self.paths():
            QMessageBox.warning(self, tr("slab_shop", self.lang), tr("shop_no_files", self.lang))
            return
        base = os.path.splitext(self.paths()[0])[0] + "-RFT.dxf"
        out, _ = QFileDialog.getSaveFileName(self, tr("slab_shop", self.lang), base, tr("dxf_filter", self.lang))
        if not out:
            return
        if not out.lower().endswith(".dxf"):
            out += ".dxf"
        from ..shop.run import summary_lines
        try:
            self.result = self.run_to(out)
        except (ValueError, OSError) as e:
            QMessageBox.critical(self, tr("slab_shop", self.lang), tr("error", self.lang, e=e))
            return
        QMessageBox.information(self, tr("slab_shop", self.lang),
                                tr("shop_done", self.lang, p=out) + "\n\n" + "\n".join(summary_lines(self.result)))
        self.accept()


class _AskThread(QThread):
    done = Signal(str, bool)

    def __init__(self, question: str, context: str, model: str, host: str):
        super().__init__()
        self.args = (question, context, model, host)

    def run(self):
        from ..assistant import ask
        try:
            self.done.emit(ask(*self.args), True)
        except (ValueError, RuntimeError) as e:
            self.done.emit(str(e), False)


class AssistantDialog(QDialog):
    """سؤال عن نتيجة الحصر الحالية؛ الموديل على سيرفر المكتب، والرد في خلفية الشاشة."""

    def __init__(self, context: str, lang: str, parent=None):
        super().__init__(parent)
        from ..assistant import DEFAULT_HOST, DEFAULT_MODEL
        self.lang, self.context, self.thread = lang, context, None
        self.setWindowTitle(tr("assistant", lang))
        self.resize(700, 500)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.host, self.model = QLineEdit(DEFAULT_HOST), QLineEdit(DEFAULT_MODEL)
        form.addRow(tr("ai_host", lang), self.host)
        form.addRow(tr("ai_model", lang), self.model)
        test = QPushButton(tr("ai_check", lang))
        test.clicked.connect(self.check)
        form.addRow(test)
        lay.addLayout(form)
        self.answer = QTextBrowser()
        lay.addWidget(self.answer)
        row = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setPlaceholderText(tr("ai_question", lang))
        self.ask_btn = QPushButton(tr("ai_ask", lang))
        self.ask_btn.clicked.connect(self.ask)
        self.question.returnPressed.connect(self.ask)
        row.addWidget(self.question)
        row.addWidget(self.ask_btn)
        lay.addLayout(row)
        note = QLabel(tr("ai_note", lang))
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        lay.addWidget(note)

    def check(self):
        from ..assistant import check_server
        ok, msg = check_server(self.host.text().strip(), self.model.text().strip())
        style = "" if ok else ' style="color:#C00000"'
        self.answer.append(f"<p{style}>{msg}</p>")

    def ask(self):
        q = self.question.text().strip()
        if not q or self.thread is not None:
            return
        self.answer.append(f"<b>{tr('ai_you', self.lang)}:</b> {q}")
        self.answer.append(f"<i>{tr('ai_wait', self.lang)}</i>")
        self.ask_btn.setEnabled(False)
        self.thread = _AskThread(q, self.context, self.model.text().strip(), self.host.text().strip())
        self.thread.done.connect(self._done)
        self.thread.start()

    def _done(self, text: str, ok: bool):
        color = "" if ok else ' style="color:#C00000"'
        self.answer.append(f"<p{color}>{text}</p>")
        self.ask_btn.setEnabled(True)
        self.question.clear()
        self.thread.wait()
        self.thread = None
