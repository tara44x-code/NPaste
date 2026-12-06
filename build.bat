@echo off
REM Builds dist\NeonPaste.exe  (run from the project folder)
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed ^
  --name NeonPaste ^
  --icon assets\icon.ico ^
  --add-data "assets;assets" ^
  --collect-all customtkinter ^
  main.py
echo.
echo Done: dist\NeonPaste.exe
pause
