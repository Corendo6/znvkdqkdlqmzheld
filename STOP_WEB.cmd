@echo off
cd /d "%~dp0"
start "" ".venv-web\Scripts\pythonw.exe" "webapp\launcher.py" --stop
