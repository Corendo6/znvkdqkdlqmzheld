@echo off
cd /d "%~dp0"
py -3 -m venv .venv-web
if errorlevel 1 goto failed
".venv-web\Scripts\python.exe" -m pip install -r webapp\requirements.txt
if errorlevel 1 goto failed
echo Setup complete. Open RUN_WEB.cmd.
pause
exit /b 0
:failed
echo Setup failed. Check Python installation and the message above.
pause
exit /b 1
