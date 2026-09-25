import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(BASE, "backend")
SOVITS = os.path.join(BASE, "vender", "GPT-SoVITS")
CMD = r"C:\Windows\System32\cmd.exe"

LOOPS = {
    "backend": (
        BACKEND,
        [CMD, "/c", f'cd /d {BACKEND} && .venv\\Scripts\\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 >> server.out.log 2>&1'],
        5,
    ),
    "wake": (
        BACKEND,
        [CMD, "/c", f'cd /d {BACKEND} && .venv\\Scripts\\python.exe wake_process.py >> wake_process.log 2>&1'],
        3,
    ),
    "sovits": (
        SOVITS,
        [CMD, "/c", f'cd /d {SOVITS} && call start_api.cmd >> sovits_supervisor.log 2>&1'],
        5,
    ),
}

name = sys.argv[1]
cwd, cmdline, delay = LOOPS[name]
env = dict(os.environ)
env["PYTHONUTF8"] = "1"
env["PYTHONIOENCODING"] = "utf-8"
CREATE_NO_WINDOW = 0x08000000

while True:
    p = subprocess.Popen(cmdline, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=CREATE_NO_WINDOW)
    p.wait()
    time.sleep(delay)