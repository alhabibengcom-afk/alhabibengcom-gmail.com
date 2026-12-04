# PyInstaller: ملف exe واحد للواجهة (اتبنى على ويندوز بـ deploy\build-exe.bat)
from PyInstaller.utils.hooks import collect_all, collect_submodules

ifc_datas, ifc_bins, ifc_hidden = collect_all("ifcopenshell")

a = Analysis(
    ["run_gui.py"],
    hiddenimports=collect_submodules("ezdxf") + collect_submodules("takeoff") + ifc_hidden,
    datas=ifc_datas,
    binaries=ifc_bins,
    excludes=["matplotlib", "tkinter", "pytest", "PyQt5", "PyQt6"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="StructuralTakeoff", console=False, upx=False)
