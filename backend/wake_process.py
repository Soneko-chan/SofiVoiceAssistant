"""Standalone Vosk wake-word listener (ISOLATED process: a crash here must never take down the API).

Posts events to the backend via POST /api/wake/push. Restart automatically by wake_supervisor.cmd.
Wake matching scans BOTH the top-1 hypothesis AND up to N best alternatives (SetMaxAlternatives).
Exact wake word triggers anywhere; fuzzy sound-alikes ('sofia'/'sofy'/'sophie') match at any
position. The 'so'/'of'/'if' spam is killed not by position but by first-letter + token-length
guards in _similar(): 2-letter particles never pass, and mid-sentence 'soft'/'sofa' are rare
enough that position gating was doing more harm (killing real 'sophie'-wise wakes) than good.
Trace with WAKE_DEBUG=true; 5s TRIGGER_COOLDOWN stops re-trigger spam.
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
    """Exact wake word, or a close sound-alike -- any token position.

    The old 0.6-fuzzy on ANY token waked on 'so'/'of'/'if'; those are killed by
    _similar()'s length + first-letter gates (2-letter particles never pass),
    not by position, which is what let real 'sophie'-wise wakes through the cracks.
    """
    tokens = tokens if tokens is not None else _tokens(text)
    for t in tokens:
        for w in WORDS:
            if t == w:
                return True
            if _similar(t, w) >= MATCH_RATIO:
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
    rec.SetMaxAlternatives(5)
    last = 0.0
    last_trigger = 0.0

    def callback(indata, frames, time_info, status):
        nonlocal last, last_trigger
        if status:
            return
        if rec.AcceptWaveform(bytes(indata)):
            res = json.loads(rec.Result())
            top = (res.get("text") or "").lower().strip()
            alts = [
                (a.get("text") or "").lower().strip()
                for a in res.get("alternatives", [])
                if (a.get("text") or "").strip()
            ]
            texts = [top] + [a for a in alts if a not in (top, "")]
            if not top and not texts:
                return
            if time.time() - last < 1.0:
                return
            last = time.time()
            print("heard:", top or texts[0], flush=True)
            if DEBUG:
                for t in [top] + texts:
                    for tok in _tokens(t):
                        for w in WORDS:
                            r = _similar(tok, w)
                            if 0.3 <= r < MATCH_RATIO:
                                sys.stderr.write("wake near-miss %r vs %r = %.2f\n" % (tok, w, r))
            if not any(is_wake(t) for t in [top] + texts):
                return
            hit = next(t for t in [top] + texts if is_wake(t))
            now = time.time()
            if now - last_trigger < TRIGGER_GAP:
                print("wake suppressed (cooldown %ss):" % TRIGGER_GAP, hit, flush=True)
                return
            last_trigger = now
            print("WAKE TRIGGERED:", hit, flush=True)
            push({"woken": True, "command": hit})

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