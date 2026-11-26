@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not exist ".venv-web\Scripts\python.exe" call SETUP_WEB.cmd
if errorlevel 1 exit /b 1
".venv-web\Scripts\python.exe" -m pip install pyinstaller
if errorlevel 1 goto failed
rem Use a separate output directory without deleting earlier build artifacts.
".venv-web\Scripts\python.exe" -m PyInstaller --noconfirm --windowed --onedir --name CoupangManager --distpath dist-web --workpath build-web --paths . --paths webapp --collect-all uvicorn --collect-all openpyxl --add-data "webapp\static;static" webapp\launcher.py
if errorlevel 1 goto failed
echo Build complete: dist-web\CoupangManager\CoupangManager.exe
pause
exit /b 0
:failed
echo Build failed. See the message above.
pause
exit /b 1
