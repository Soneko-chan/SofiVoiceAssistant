"""Standalone Vosk wake-word listener (ISOLATED process: a crash here must never take down the API).

Posts events to the backend via POST /api/wake/push. Restart automatically by wake_supervisor.cmd.
Wake matching is fuzzy (sound-alikes like 'sonia'/'sofia' count as 'sofi').
"""
import difflib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

import sounddevice as sd
from dotenv import load_dotenv
from vosk import KaldiRecognizer, Model

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

BACKEND = os.environ.get("SOFI_BACKEND", "http://127.0.0.1:8000").rstrip("/")
TOKEN = os.environ.get("WAKE_TOKEN", "")
_RAW_DIR = os.environ.get("VOSK_DIR", "")
if _RAW_DIR and not os.path.isabs(_RAW_DIR):
    _ROOT = os.environ.get("SOFI_DATA_ROOT", str(BASE.parent))
    _RAW_DIR = os.path.join(_ROOT, _RAW_DIR)
MODEL_DIR = _RAW_DIR
WORDS = [w.strip().lower() for w in os.environ.get("WAKE_WORDS", "sofi").split(",")]


def is_wake(text):
    """Exact or sound-alike match against wake words (Vosk mishears 'sofi' as 'sonia'/'sofia')."""
    tokens = [t for t in re.findall(r"[a-z']+", (text or "").lower())]
    for t in tokens:
        for w in WORDS:
            if t == w:
                return True
            if difflib.SequenceMatcher(None, t, w).ratio() >= 0.6:
                return True
    return False


def push(ev):
    data = json.dumps(ev).encode("utf-8")
    req = urllib.request.Request(
        f"{BACKEND}/api/wake/push",
        data=data,
        headers={"Content-Type": "application/json", "X-Wake-Token": TOKEN},
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=3).read()
    except Exception as e:
        sys.stderr.write("push failed: %s\n" % e)


def main():
    if not MODEL_DIR or not os.path.isdir(MODEL_DIR):
        sys.stderr.write("VOSK_DIR=%r not found; set it in backend/.env (see README)\n" % MODEL_DIR)
        sys.exit(2)
    model = Model(MODEL_DIR)
    rec = KaldiRecognizer(model, 16000)
    last = 0.0

    def callback(indata, frames, time_info, status):
        nonlocal last
        if status:
            return
        if rec.AcceptWaveform(bytes(indata)):
            text = json.loads(rec.Result()).get("text", "").lower().strip()
            if not text or time.time() - last < 1.0:
                return
            last = time.time()
            print("heard:", text, flush=True)
            if is_wake(text):
                print("WAKE TRIGGERED:", text, flush=True)
                push({"woken": True, "command": text})

    with sd.InputStream(
        samplerate=16000,
        channels=1,
        dtype="int16",
        blocksize=8000,
        callback=callback,
    ):
        print("wake listening:", WORDS, flush=True)
        time.sleep(3600)


if __name__ == "__main__":
    print("wake_process start", flush=True)
    while True:
        try:
            main()
        except Exception as e:
            sys.stderr.write("wake error: %s\n" % e)
        time.sleep(2.0)