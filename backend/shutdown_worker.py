"""Detached shutdown worker: kills the whole service stack even after its parent dies.

The backend endpoint /api/shutdown only spawns this script (DETACHED_PROCESS) and returns;
if the backend kills itself mid-teardown the work here still completes. Steps:
1. `taskkill /T` kills each supervisor's process tree (backend/wake/sovits).
2. A PowerShell cmdline sweep kills orphaned detached workers (GPT-SoVITS api_v2 is
   launched via `start`, so it can outlive its tree) and any supervisor that survived.
Every step is flushed to shutdown_worker.log so failures are visible.
"""
import subprocess
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
NO_WINDOW = 0x08000000
LOG = BASE / "shutdown_worker.log"

time.sleep(2.0)  # give the /api/shutdown response a head start

logf = open(LOG, "a", encoding="utf-8")


def step(msg):
    logf.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))
    logf.flush()


step("shutdown worker start")
try:
    for pid_file in sorted((BASE / ".run").glob("*.pid")):
        try:
            pid = int(pid_file.read_text().strip())
        except Exception:
            continue
        r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, creationflags=NO_WINDOW)
        step("taskkill pid=%s rc=%s out=%s err=%s" % (
            pid, r.returncode,
            (r.stdout or b"").decode("utf-8", "replace").strip()[:60],
            (r.stderr or b"").decode("utf-8", "replace").strip()[:60]))
    ps = (
        "Get-CimInstance Win32_Process -Filter \"Name='python.exe' or Name='pythonw.exe'\" | "
        "Where-Object { $_.CommandLine -match 'uvicorn main:app|wake_process\\.py|api_v2\\.py|supervisor\\.py' } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, creationflags=NO_WINDOW)
    step("sweep rc=%s (%s)" % (
        r.returncode,
        (r.stdout or b"").decode("utf-8", "replace").strip()[:80]))
    step("shutdown: stack stopped")
except Exception as e:
    step("FAILED: %r" % e)
finally:
    logf.close()