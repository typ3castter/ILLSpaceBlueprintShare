@echo off
REM ============================================================
REM  Build ILLSpaceBlueprintShare.exe  (run this on Windows)
REM  Requires Python installed once on THIS machine only.
REM  Your users do NOT need Python -- they just get the .exe.
REM ============================================================

echo Installing PyInstaller (if needed)...
py -m pip install --upgrade pyinstaller || python -m pip install --upgrade pyinstaller

echo Building single-file executable...
py -m PyInstaller --onefile --windowed --name "ILLSpaceBlueprintShare" bp_share_gui.py || ^
python -m PyInstaller --onefile --windowed --name "ILLSpaceBlueprintShare" bp_share_gui.py

echo.
echo ============================================================
echo  Done. Your app is here:   dist\ILLSpaceBlueprintShare.exe
echo  Give THAT single file to anyone -- no Python needed.
echo ============================================================
pause
