"""GPT-SoVITS lifecycle control: lazy wake-up + idle sleep.

GPT-SoVITS (~3.5 GB, torch fp32 on CPU) is the biggest non-LLM memory consumer.
Its VOICE must stay exactly as-is (user requirement), so the RAM is reclaimed by
STOPPING the sovits supervisor tree after an idle window and lazily RE-SPAWNING it
(WMI create, same trick as start_sofi.ps1) on the next EN/zh/ja/ko/yue request -
never by swapping the voice.

The sovits supervisor (backend/supervisor.py, role 'sovits') auto-restarts its
python worker on crash, so 'sleeping' = killing the SUPERVISOR's own tree, and
'waking' = spawning a fresh 'sovits' supervisor via WMI so its parent becomes
WmiPrvSE (not the backend, whose tree the shutdown worker kills).
"""
import ctypes
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import config as cfg
from config import log
from process.tts_func import sovits_ping

_last_used = 0.0

SLEEP_MIN = cfg.SOVITS_IDLE_SLEEP_MIN
SPIN_WAIT = cfg.SOVITS_SPIN_MAX_WAIT or 120.0


def _process_alive(pid):
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        return code.value == 259  # STILL_ACTIVE
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def _supervisor_pid():
    try:
        return int((cfg.BASE / ".run" / "sovits.pid").read_text().strip())
    except Exception:
        return None


def _spawn_supervisor():
    """Launch a 'sovits' supervisor detached via WMI (parent = WmiPrvSE)."""
    pyw = Path(sys.executable).with_name("pythonw.exe")
    args = f"\"{pyw}\" \"{cfg.BASE / 'supervisor.py'}\" sovits"
    create = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create "
              f"-Arguments @{{CommandLine='{args}'}}; $r")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", create],
                       capture_output=True, timeout=30, creationflags=flags)
        log.info("sovits service: supervisor re-spawned")
        return True
    except Exception as e:
        log.warning("sovits spawn failed: %s", e)
        return False


def is_up():
    return sovits_ping.ready(max_age=1.0)


def notify_used():
    """Record TTS use so the idle-sleep timer is reset."""
    global _last_used
    _last_used = time.time()


def ensure_up():
    """Make sure the sovits API answers; lazy re-spawn the supervisor if it is sleeping."""
    if is_up():
        return True
    log.info("SOVITS sleeping; waking it up (first EN/ja reply may take a moment)...")
    if not _spawn_supervisor():
        return False
    deadline = time.monotonic() + SPIN_WAIT
    while time.monotonic() < deadline:
        if sovits_ping.ready(max_age=0):
            log.info("SOVITS awake")
            return True
        time.sleep(1.0)
    log.warning("SOVITS did not wake within %.0fs", SPIN_WAIT)
    return False


def sleep_now():
    """Stop the whole sovits supervisor tree — the only real way to free its ~3.5 GB."""
    if SLEEP_MIN <= 0:
        return
    pid = _supervisor_pid()
    if not pid or not _process_alive(pid):
        return
    idle_for = (time.time() - _last_used) if _last_used else 0.0
    log.info("SOVITS idle %.0fs -> sleeping (frees ~3.5 GB)", idle_for)
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, timeout=30)
    except Exception as e:
        log.warning("sovits sleep kill failed: %s", e)
    sweep = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python' "
             "-and $_.CommandLine -match 'api_v2\\.py' } | "
             "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", sweep],
                       capture_output=True, timeout=30)
    except Exception:
        pass


def _idle_monitor():
    if SLEEP_MIN <= 0:
        return
    while True:
        try:
            if is_up() and _last_used and (time.time() - _last_used) > SLEEP_MIN * 60:
                sleep_now()
        except Exception as e:
            log.warning("sovits idle monitor error: %s", e)
        time.sleep(30)


def start_idle_monitor():
    """background thread started from FastAPI lifespan."""
    threading.Thread(target=_idle_monitor, daemon=True).start()


def sovits_pid():
    pid = _supervisor_pid()
    return pid if (pid and _process_alive(pid)) else None