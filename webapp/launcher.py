"""Single-PC launcher; loopback only, snapshot backup before first web use."""
from contextlib import closing
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
import uvicorn
from backend import create_app

PORT = 18741
HOME = Path(os.environ['APPDATA'])/'CoupangManager'
DB = Path(os.environ.get('COUPANG_WEB_DB', str(HOME/'coupang_manager.db')))
STATE = HOME/'web-session.json'


def open_browser(url):
    candidates = [Path(os.environ.get(key,''))/suffix for key,suffix in [
        ('PROGRAMFILES','Google/Chrome/Application/chrome.exe'),
        ('PROGRAMFILES(X86)','Google/Chrome/Application/chrome.exe'),
        ('LOCALAPPDATA','Google/Chrome/Application/chrome.exe')]]
    for executable in candidates:
        if executable.is_file():
            subprocess.Popen([str(executable), '--new-window', '--window-size=1600,900', url])
            return
    webbrowser.open(url)


def main():
    HOME.mkdir(parents=True, exist_ok=True)
    if '--stop' in sys.argv:
        state=json.loads(STATE.read_text())
        req=urllib.request.Request(f'http://127.0.0.1:{PORT}/api/shutdown', data=b'',headers={'Authorization':'Bearer '+state['token']},method='POST')
        with urllib.request.urlopen(req,timeout=5): pass
        return
    # A file lock prevents two simultaneous double-clicks from starting servers.
    import msvcrt
    lock = open(HOME/'web-server.lock','a+b')
    lock.seek(0); lock.write(b'0'); lock.flush(); lock.seek(0)
    try: msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        for _ in range(40):
            try:
                state = json.loads(STATE.read_text())
                req=urllib.request.Request(f'http://127.0.0.1:{PORT}/api/dashboard',headers={'Authorization':'Bearer '+state['token']})
                with urllib.request.urlopen(req,timeout=2) as response:
                    if response.status == 200:
                        open_browser(f'http://127.0.0.1:{PORT}/#session='+state['token']); return
            except (OSError,ValueError,KeyError): time.sleep(.25)
        raise RuntimeError('웹 서버 시작 중입니다. 잠시 후 다시 실행하세요.')
    if not DB.is_file(): raise FileNotFoundError('기존 DB를 찾을 수 없습니다. %APPDATA%\\CoupangManager 폴더에 백업 DB를 복원한 후 실행하세요.')
    backups = HOME/'backups'; backups.mkdir(exist_ok=True)
    backup = backups/('before-web-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.db')
    with closing(sqlite3.connect(DB.resolve().as_uri()+'?mode=ro',uri=True)) as source:
        with closing(sqlite3.connect(backup)) as dest: source.backup(dest)
    from service import core
    core.migrate_legacy_secrets(DB)
    token = secrets.token_urlsafe(32)
    url=f'http://127.0.0.1:{PORT}'
    STATE.write_text(json.dumps({'token':token}),encoding='utf-8')
    def ready():
        for _ in range(80):
            try:
                with urllib.request.urlopen(url+'/health',timeout=1) as response:
                    if json.load(response).get('app')=='coupang-local-web':
                        open_browser(url+'/#session='+token); return
            except (OSError,ValueError): time.sleep(.25)
    threading.Thread(target=ready,daemon=True).start()
    try:
        server=None
        def shutdown(): server.should_exit=True
        server=uvicorn.Server(uvicorn.Config(create_app(DB,token,shutdown),host='127.0.0.1',port=PORT,access_log=False,log_level='warning',log_config=None))
        server.run()
    finally:
        STATE.unlink(missing_ok=True)
        lock.close()


if __name__=='__main__':
    try: main()
    except Exception as exc:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,str(exc),'쿠팡 웹 실행 오류',0x10)
