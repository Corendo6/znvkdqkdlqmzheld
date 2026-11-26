"""Install the one application launcher on the Windows desktop."""
import os
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parent.parent
env=dict(os.environ,COUPANG_APP_ROOT=str(root))
script=r'''
$project=$env:COUPANG_APP_ROOT
$shell=New-Object -ComObject WScript.Shell
$desktop=[Environment]::GetFolderPath('Desktop')
$shortcut=$shell.CreateShortcut((Join-Path $desktop '쿠팡 관리 프로그램.lnk'))
$shortcut.TargetPath=Join-Path $project '.venv-web\Scripts\pythonw.exe'
$shortcut.Arguments='"'+(Join-Path $project 'webapp\launcher.py')+'"'
$shortcut.WorkingDirectory=$project
$shortcut.Description='쿠팡 관리 프로그램 - 로컬 웹 UI'
$shortcut.Save()
'''
subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],env=env,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
print('바탕화면에 쿠팡 관리 프로그램 아이콘을 만들었습니다.')
