"""نقطة تشغيل ملف exe (PyInstaller). التشغيل العادي: python -m takeoff.gui"""
import sys

from takeoff.gui.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
