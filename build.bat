@echo off
REM Builds dist\NPASTE.exe  (run from the project folder)
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed ^
  --name NPASTE ^
  --icon assets\icon.ico ^
  --add-data "assets;assets" ^
  main.py
echo.
echo Done: dist\NPASTE.exe
pause
