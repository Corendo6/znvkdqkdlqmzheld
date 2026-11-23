@echo off
cd /d "%~dp0"
if not exist ".venv-web\Scripts\pythonw.exe" (
 echo Please run SETUP_WEB.cmd once before opening the web app.
 pause
 exit /b 1
)
start "" ".venv-web\Scripts\pythonw.exe" "webapp\launcher.py"
