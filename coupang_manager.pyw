"""Compatibility entry point: launch the single React/FastAPI application."""
from pathlib import Path
import runpy
import subprocess
import sys

root=Path(__file__).resolve().parent
runtime=root/'.venv-web/Scripts/pythonw.exe'
if not getattr(sys,'frozen',False) and runtime.is_file() and Path(sys.executable).resolve()!=runtime.resolve():
    subprocess.Popen([str(runtime),str(root/'webapp/launcher.py')],cwd=root)
else:
    sys.path.insert(0,str(root/'webapp'))
    runpy.run_path(str(root/'webapp/launcher.py'),run_name='__main__')
