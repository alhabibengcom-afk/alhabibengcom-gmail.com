@echo off
rem Build StructuralTakeoff.exe on a Windows machine that has Python 3.11+ (needs internet once for pip).
cd /d "%~dp0.."
python -m pip install -r requirements.txt pyinstaller || exit /b 1
python -m pytest -q tests || exit /b 1
python -m PyInstaller --noconfirm takeoff.spec || exit /b 1
echo.
echo Done: dist\StructuralTakeoff.exe  (copy it to each engineer's machine; no Python needed)
