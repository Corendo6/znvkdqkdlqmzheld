@echo off
cd /d "%~dp0"
if not exist ".venv-web\Scripts\python.exe" call SETUP_WEB.cmd
if errorlevel 1 exit /b 1
".venv-web\Scripts\python.exe" "webapp\create_shortcut.py"
pause
