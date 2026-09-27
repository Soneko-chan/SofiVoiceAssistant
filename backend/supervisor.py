import ctypes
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

LOCK_DIR = os.path.join(BACKEND, ".run")
LOCK_FILE = os.path.join(LOCK_DIR, name + ".pid")


def _pid_alive(pid):
    """Windows-friendly process existence check (os.kill(pid, 0) is NOT an existence probe here)."""
    # PROCESS_QUERY_LIMITED_INFORMATION
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        return code.value == 259  # STILL_ACTIVE
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def acquire_lock():
    """One supervisor instance per role; refuse instead of spawning twin watchers."""
    try:
        os.makedirs(LOCK_DIR, exist_ok=True)
        if os.path.exists(LOCK_FILE):
            try:
                with open(LOCK_FILE, "r") as f:
                    old = int(f.read().strip())
            except Exception:
                old = -1
            if old > 0 and _pid_alive(old):
                sys.stderr.write("supervisor %r already running (pid %d); exit\n" % (name, old))
                sys.exit(0)
        with open(LOCK_FILE, "w") as f:
            f.write(str(os.getpid()))
    except Exception as e:
        sys.stderr.write("lock acquire failed for %r: %s\n" % (name, e))


cwd, cmdline, delay = LOOPS[name]
acquire_lock()
env = dict(os.environ)
env["PYTHONUTF8"] = "1"
env["PYTHONIOENCODING"] = "utf-8"
if name == "sovits":
    # Torch allocates a per-thread arena for each CPU core (22 here). Capping threads
    # keeps GPT-SoVITS resident memory and CPU contention well below the ceiling.
    env["OMP_NUM_THREADS"] = "8"
    env["MKL_NUM_THREADS"] = "8"
CREATE_NO_WINDOW = 0x08000000

while True:
    p = subprocess.Popen(cmdline, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=CREATE_NO_WINDOW)
    p.wait()
    time.sleep(delay)