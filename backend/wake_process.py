"""Standalone Vosk wake-word listener (ISOLATED process: a crash here must never take down the API).

Posts events to the backend via POST /api/wake/push. Restart automatically by wake_supervisor.cmd.
Wake matching: exact wake word anywhere; fuzzy sound-alikes ('sofy'/'sofia') only in
very short utterances (<=3 words) or at the START of a longer phrase. Gated by
first-letter + token-length checks that kill the 'so'/'of'/'if' spam.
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

MATCH_RATIO = float(os.environ.get("WAKE_MATCH_RATIO", "0.6"))
TRIGGER_GAP = float(os.environ.get("WAKE_TRIGGER_COOLDOWN", "5.0"))
DEBUG = os.environ.get("WAKE_DEBUG", "").lower() in ("1", "true", "yes")


def _tokens(text):
    return [t for t in re.findall(r"[a-z']+", (text or "").lower())]


def _similar(a, b):
    if a[:1] != b[:1]:
        return 0.0
    if len(a) < len(b) - 1 or len(a) > len(b) + 2:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def is_wake(text, tokens=None):
    """Exact wake word, or a close sound-alike gated against the false-positive flood.

    The old 0.6-fuzzy on ANY token waked on 'so'/'of'/'if' (mid-sentence, ratio ~0.66);
    the length + first-letter + short/start-position guards below are what fix that.
    """
    tokens = tokens if tokens is not None else _tokens(text)
    for t in tokens:
        for w in WORDS:
            if t == w:
                return True
    short = len(tokens) <= 3
    for i, t in enumerate(tokens):
        for w in WORDS:
            r = _similar(t, w)
            if r >= MATCH_RATIO and (short or i == 0):
                return True
            if DEBUG and 0.45 <= r < MATCH_RATIO:
                sys.stderr.write("wake near-miss %r vs %r = %.2f\n" % (t, w, r))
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
    last_trigger = 0.0

    def callback(indata, frames, time_info, status):
        nonlocal last, last_trigger
        if status:
            return
        if rec.AcceptWaveform(bytes(indata)):
            text = json.loads(rec.Result()).get("text", "").lower().strip()
            if not text or time.time() - last < 1.0:
                return
            last = time.time()
            print("heard:", text, flush=True)
            if not is_wake(text):
                return
            now = time.time()
            if now - last_trigger < TRIGGER_GAP:
                print("wake suppressed (cooldown %ss):" % TRIGGER_GAP, text, flush=True)
                return
            last_trigger = now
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