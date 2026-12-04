# PyInstaller: ملف exe واحد للواجهة (اتبنى على ويندوز بـ deploy\build-exe.bat)
from PyInstaller.utils.hooks import collect_submodules

a = Analysis(
    ["run_gui.py"],
    hiddenimports=collect_submodules("ezdxf") + collect_submodules("takeoff"),
    excludes=["matplotlib", "tkinter", "pytest", "PyQt5", "PyQt6"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="StructuralTakeoff", console=False, upx=False)
