"""Standalone Vosk wake-word listener (ISOLATED process: a crash here must never take down the API).

Posts events to the backend via POST /api/wake/push. Restart automatically by wake_supervisor.cmd.
"""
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
MODEL_DIR = os.environ.get("VOSK_DIR", "")
WORDS = [w.strip().lower() for w in os.environ.get("WAKE_WORDS", "sofi").split(",")]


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
            if any(re.search(r"\b" + re.escape(w) + r"\b", text) for w in WORDS):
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