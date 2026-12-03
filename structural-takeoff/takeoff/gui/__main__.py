"""تشغيل الواجهة: python -m takeoff.gui [مشروع.takeoff أو مشروع.json] [--en]"""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = "en" if "--en" in argv else "ar"
    files = [a for a in argv if not a.startswith("--")]
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Structural Takeoff")
    win = MainWindow(lang=lang)
    if files:
        win.open_path(files[0])
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
