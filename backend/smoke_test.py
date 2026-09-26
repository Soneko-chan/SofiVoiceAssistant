"""Sofi backend smoke test: health, wake push/poll, RU chat (piper), EN chat (GPT-SoVITS), voice-drop folder."""
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

import config as cfg

URL = os.environ.get("SOFI_BACKEND", "http://127.0.0.1:8000").rstrip("/")
BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
TOKEN = os.environ.get("WAKE_TOKEN", "")

RESULTS = []


def report(name, ok, note=""):
    RESULTS.append((name, ok, note))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{(' - ' + note) if note else ''}", flush=True)


def make_ru_sample():
    """Synthesize a short RU utterance with Piper -> wav (int16 16k) for the STT round."""
    import wave

    out = BASE / "samples" / "_smoke_ru.wav"
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run(
        [str(cfg.PIPER_BIN), "--model", str(cfg.PIPER_VOICE_RU),
         "--output_raw", "--output_file", "-"],
        input="Сенпай, тест системы, ня.".encode("utf-8"),
        capture_output=True,
    )
    if p.returncode != 0 or not p.stdout:
        return None
    pcm = p.stdout
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(pcm)
    return out


def chat(raw_path, lang, timeout):
    with open(raw_path, "rb") as f:
        r = requests.post(f"{URL}/api/chat", files={"audio": (raw_path.name, f, "audio/wav")},
                          data={"lang": lang}, timeout=timeout)
    return r


def main():
    # 1. health
    try:
        r = requests.get(f"{URL}/api/health", timeout=5)
        h = r.json()
        report("health", r.status_code == 200 and h.get("status") == "ok" and h.get("stt_ready"),
               json.dumps(h))
    except Exception as e:
        report("health", False, str(e))
        print("backend unreachable - aborting", flush=True)
        sys.exit(1)

    # 2. wake push/poll roundtrip
    try:
        r = requests.post(f"{URL}/api/wake/push", json={"woken": True, "command": "test sofi"},
                          headers={"X-Wake-Token": TOKEN}, timeout=5)
        p1 = r.ok and r.json().get("ok")
        p2 = requests.get(f"{URL}/api/wake/poll", timeout=5).json().get("woken") is True
        p3 = requests.get(f"{URL}/api/wake/poll", timeout=5).json().get("woken") is False
        report("wake push/poll (one-shot)", p1 and p2 and p3, f"push={p1} poll_woken={p2} consumed={p3}")
    except Exception as e:
        report("wake push/poll", False, str(e))

    # 3. RU chat (piper TTS, should be fast)
    smp = make_ru_sample()
    if smp:
        t0 = time.time()
        try:
            r = chat(smp, "ru", 120)
            d = r.json()
            ok = r.status_code == 200 and d.get("assistant_text") and d.get("audio_base64") and d.get("lip_params")
            report("RU chat (STT->LLM->Piper)", ok,
                   f"{round(time.time() - t0, 1)}s | user='{d.get('user_text', '')}' | reply='{d.get('assistant_text', '')[:60]}'")
        except Exception as e:
            report("RU chat (STT->LLM->Piper)", False, str(e))
    else:
        report("RU chat (STT->LLM->Piper)", False, "piper synth failed")

    # 4. EN chat (GPT-SoVITS route, long first time)
    ref = BASE / "samples" / "sofi_ref.wav"
    if ref.exists():
        t0 = time.time()
        try:
            r = chat(ref, "en", 420)
            d = r.json()
            ok = r.status_code == 200 and d.get("audio_base64")
            report("EN chat (STT->LLM->GPT-SoVITS)", ok,
                   f"{round(time.time() - t0, 1)}s | user='{d.get('user_text', '')[:40]}' | reply='{d.get('assistant_text', '')[:60]}'")
        except Exception as e:
            report("EN chat (STT->LLM->GPT-SoVITS)", False, str(e))
    else:
        report("EN chat (STT->LLM->GPT-SoVITS)", False, "no sofi_ref.wav")

    # 5. voice drop folder auto-processing
    if ref.exists():
        inc = BASE / "samples" / "incoming"
        inc.mkdir(parents=True, exist_ok=True)
        drop = inc / "smoke_voice.wav"
        import shutil
        shutil.copyfile(ref, drop)
        status = BASE / "samples" / "voice_status.txt"
        ok = False
        for _ in range(30):
            time.sleep(2)
            if status.exists() and "smoke_voice.wav" in status.read_text(encoding="utf-8", errors="replace"):
                ok = True
                break
        report("voice drop (auto-analyze & apply)", ok,
               status.read_text(encoding="utf-8", errors="replace").strip() if status.exists() else "no status")
    else:
        report("voice drop (auto-analyze & apply)", False, "no sofi_ref.wav")

    # 6. Japanese Teacher: text roundtrip (trigger -> lesson -> stop)
    try:
        r1 = requests.post(f"{URL}/api/tutor/text", json={"text": "Let's learn Japanese", "lang": "auto"}, timeout=300)
        d1 = r1.json()
        ok1 = r1.status_code == 200 and d1.get("mode") == "tutor" and d1.get("action") == "start" and d1.get("japanese")

        r2 = requests.post(f"{URL}/api/tutor/text", json={"text": "昨日、友達と映画を見に行きました。", "lang": "ja"}, timeout=300)
        d2 = r2.json()
        spoken_clean = "[" not in d2.get("japanese", "") and "(" not in d2.get("japanese", "")
        ok2 = r2.status_code == 200 and d2.get("mode") == "tutor" and d2.get("action") == "lesson" \
            and d2.get("japanese") and spoken_clean

        r3 = requests.post(f"{URL}/api/tutor/text", json={"text": "stop", "lang": "ja"}, timeout=300)
        ok3 = r3.status_code == 200 and r3.json().get("action") == "stop"

        report("tutor text (start->lesson->stop)", ok1 and ok2 and ok3,
               f"start_ja='{d1.get('japanese', '')[:30]}' lesson_ja='{d2.get('japanese', '')[:30]}' "
               f"romaji='{d2.get('romaji', '')[:36]}' en='{d2.get('translation', '')[:30]}' "
               f"spoken_clean={spoken_clean}")
    except Exception as e:
        report("tutor text (start->lesson->stop)", False, str(e))

    # summary
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n=== {passed}/{len(RESULTS)} passed ===", flush=True)
    sys.exit(0 if passed == len(RESULTS) else 2)


if __name__ == "__main__":
    main()