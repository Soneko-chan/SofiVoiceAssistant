"""Sofi backend FastAPI app: /api/health, /api/chat, /api/wake/*, /api/voice."""
import base64
import os
import queue
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import requests
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware

import config as cfg
import japanese_tutor
import lip_sync
from config import log

_START = time.time()
_stt_ready = False
_wake_events = queue.Queue()

DROP_DIR = cfg.BASE / "samples" / "incoming"
DONE_DIR = cfg.BASE / "samples" / "done"
_VOICE_EXTS = (".wav", ".mp3", ".m4a", ".aac", ".mp4", ".ogg", ".flac", ".opus", ".webm")


def _timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _warmup():
    global _stt_ready
    try:
        t0 = time.time()
        from process.asr_func import asr_stt
        asr_stt.init()
        _stt_ready = True
        log.info("STT warmed in %.1fs", time.time() - t0)
    except Exception as e:
        log.error("STT warmup failed: %s", e)


@asynccontextmanager
async def lifespan(app):
    threading.Thread(target=_warmup, daemon=True).start()
    threading.Thread(target=_watch_voice_drop, daemon=True).start()
    threading.Thread(target=_preload_llm, daemon=True).start()
    threading.Thread(target=_warmup_tts, daemon=True).start()
    from process.tts_func import sovits_service
    sovits_service.start_idle_monitor()
    yield


def _preload_llm():
    from process.llm_funcs import llm_ollama
    # ensure_ollama() also STARTS Ollama if the reboot left it off, so the brain is
    # online by the time the pet window opens instead of answering 'my brain is offline'.
    llm_ollama.warmup(timeout=90)


def _warmup_tts():
    """Pre-compile GPT-SoVITS models (PNG prompt etc.) so the first EN chat is instantly fast."""
    from config import GPT_SOVITS_WARMUP
    if not GPT_SOVITS_WARMUP:
        return
    from process.tts_func import sovits_ping
    t0 = time.time()
    for _ in range(60):
        if sovits_ping.ready():
            break
        time.sleep(2)
    else:
        log.warning("TTS warmup skipped: GPT-SoVITS not up within 120s")
        return
    text = cfg.SOVITS_PROMPT_TEXT or "Sofi here."
    lang = cfg.SOVITS_PROMPT_LANG if cfg.SOVITS_PROMPT_TEXT else "en"
    try:
        out = sovits_ping.synthesize(text, lang)
        from process.tts_func import sovits_service
        sovits_service.notify_used()
        tmp = cfg.BASE / "samples" / "_warmup.wav"
        tmp.write_bytes(out)
        tmp.unlink(missing_ok=True)
        log.info("TTS warmed in %.1fs (%d bytes)", time.time() - t0, len(out))
    except Exception as e:
        log.warning("TTS warmup failed: %s", e)


app = FastAPI(title="Sofi Backend", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    from process.llm_funcs import llm_ollama
    from process.tts_func import tts_engine
    return {
        "status": "ok",
        "stt_ready": _stt_ready,
        "model": llm_ollama.detect_model() or "none",
        "tts": tts_engine.get_active_backend(),
        "tts_latency_s": round(tts_engine.latency(), 1),
        "uptime_s": int(time.time() - _START),
    }


@app.post("/api/shutdown")
def shutdown():
    """Stop the local service stack (backend + wake + sovits) and unload the LLM model.

    Called by the pet window's quit path. The response returns BEFORE the teardown thread
    kills its own supervisor tree, so the client sees 'stopping'. Ollama serve daemon is
    left up (few hundred MB, and the next launch boots the brain instantly); only the
    loaded model runner is released. Killed processes will be respawned by start_sofi.ps1
    on next launch.
    """
    def _halt():
        time.sleep(0.6)  # let the response flush before tearing the stack down
        try:
            ps = requests.get(f"{cfg.OLLAMA_URL}/api/ps", timeout=5).json().get("models", [])
            for m in ps:
                requests.post(f"{cfg.OLLAMA_URL}/api/generate",
                              json={"model": m["name"], "prompt": "", "keep_alive": 0, "stream": False},
                              timeout=10)
        except Exception as e:
            log.warning("ollama unload at shutdown failed: %s", e)
        # The real teardown runs in a separate worker spawned via WMI (like start_sofi.ps1):
        # its parent becomes WmiPrvSE, so taskkill /T on the supervisor trees can NEVER hit it
        # (an earlier DETACHED_PROCESS child sat inside the backend's own tree and died with it,
        # leaving wake/sovits supervisors + orphaned sovits worker alive).
        pyw = Path(sys.executable).with_name("pythonw.exe")
        args = f"\"{pyw}\" \"{cfg.BASE / 'shutdown_worker.py'}\""
        create = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create "
                  f"-Arguments @{{CommandLine='{args}'}}; $r")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", create],
                           capture_output=True,
                           timeout=30,
                           creationflags=flags)
        except Exception as e:
            log.warning("failed to spawn shutdown worker: %s", e)
        log.info("shutdown: teardown worker dispatched")

    threading.Thread(target=_halt, daemon=True).start()
    return {"status": "stopping"}


@app.get("/api/wake/poll")
def wake_poll():
    try:
        return _wake_events.get(block=False)
    except queue.Empty:
        return {"woken": False, "command": ""}


@app.post("/api/wake/push")
async def wake_push(request: Request):
    if cfg.WAKE_TOKEN and request.headers.get("X-Wake-Token", "") != cfg.WAKE_TOKEN:
        raise HTTPException(status_code=403, detail="bad token")
    body = await request.json()
    _wake_events.put({"woken": bool(body.get("woken")), "command": body.get("command", "")})
    return {"ok": True}


def _audio_b64(wav):
    return ("data:audio/wav;base64," + base64.b64encode(wav).decode()) if wav else ""


def _tutor_response(tutor, user_text):
    """Build the /api/chat|/api/tutor/text payload.

    TTS voices ONLY the pure Japanese reply (`japanese`). Romaji + English
    translation are display-only annotations; labels never reach text or TTS.
    """
    from process.tts_func import tts_engine
    spoken = (tutor.get("japanese") or "").strip()
    full = " ".join(part for part in [
        spoken,
        f"({tutor['romaji']})" if tutor.get("romaji") else "",
        f"({tutor['translation']})" if tutor.get("translation") else "",
    ] if part).strip()
    display = full
    if tutor["action"] == "start":
        display = full + "\n" + japanese_tutor.START_EN_HINT
    elif tutor["action"] == "stop":
        display = full + "\n" + japanese_tutor.STOP_EN_HINT
    elif not spoken:
        display = "ごめんね、もう一度言ってみてください！\n(my brain is offline, try again)"
    wav = None
    if spoken:
        try:
            wav = tts_engine.synthesize(spoken, "ja")
        except Exception as e:
            log.warning("tutor TTS failed: %s", e)
    return {
        "user_text": user_text,
        "assistant_text": display,
        "audio_base64": _audio_b64(wav),
        "lip_params": lip_sync.lip_params(wav) if wav else [],
        "mode": "tutor",
        "action": tutor.get("action", "lesson"),
        "japanese": spoken,
        "romaji": tutor.get("romaji", "") or "",
        "translation": tutor.get("translation", "") or "",
        "correction": tutor.get("correction", "") or "",
        "question": tutor.get("question", "") or "",
    }


def _save_voice_meta(prompt_text, prompt_lang):
    import yaml as _yaml
    p = cfg.BASE / "character_config.yaml"
    data = _yaml.safe_load(p.read_text(encoding="utf-8"))
    data.setdefault("sovits_ping_config", {})["prompt_text"] = prompt_text
    data["sovits_ping_config"]["prompt_lang"] = prompt_lang
    p.write_text(_yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _ffmpeg_hint():
    return cfg.FFMPEG_BIN


def _decode_with_ffmpeg(raw: bytes):
    import subprocess

    import soundfile as sf

    from process.wav_utils import resample_linear

    tmp_in = cfg.BASE / "samples" / "_incoming_src.bin"
    tmp_out = cfg.BASE / "samples" / "_incoming_ffmpeg.wav"
    tmp_in.write_bytes(raw)
    subprocess.run(
        [_ffmpeg_hint(), "-y", "-i", str(tmp_in), "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", str(tmp_out)],
        capture_output=True,
        creationflags=0x08000000,
        timeout=120,
    )
    data, rate = sf.read(str(tmp_out), dtype="float32")
    tmp_in.unlink(missing_ok=True)
    tmp_out.unlink(missing_ok=True)
    if rate != 16000:
        data = resample_linear(data, rate, 16000)
    return data, 16000


def _apply_voice_bytes(raw: bytes, source_name: str):
    """Normalize -> transcribe -> make it the live reference. Returns (text, lang)."""
    import io

    import soundfile as sf

    from process.asr_func import asr_stt
    from process.wav_utils import resample_linear

    tmp_wav = cfg.BASE / "samples" / "_incoming.wav"

    try:
        data, rate = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
    except Exception:
        data, rate = _decode_with_ffmpeg(raw)
    if data.ndim == 2 and data.shape[1] > 1:
        data = data.mean(axis=1, keepdims=False)
    elif data.ndim == 2:
        data = data[:, 0]
    if rate != 16000:
        data = resample_linear(data, rate, 16000)
    sf.write(str(tmp_wav), data, 16000, subtype="PCM_16")

    text = asr_stt.transcribe(tmp_wav.read_bytes(), "auto").strip()
    tmp_wav.unlink(missing_ok=True)
    if len(text) < 3:
        raise ValueError("speech not recognized: %r" % text)

    has_cyrillic = any("\u0400" <= c <= "\u04ff" for c in text)
    lang = "auto" if has_cyrillic else "en"
    ref = cfg.SOVITS_REF_AUDIO_PATH
    ref.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(ref), data, 16000, subtype="PCM_16")
    _save_voice_meta(text, lang)
    cfg.SOVITS_PROMPT_TEXT = text
    cfg.SOVITS_PROMPT_LANG = lang
    log.info("voice reference updated from %s: %s (prompt_lang=%s)", source_name, text, lang)
    return text, lang


def _watch_voice_drop():
    DROP_DIR.mkdir(parents=True, exist_ok=True)
    DONE_DIR.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            for p in list(DROP_DIR.iterdir()):
                if not p.is_file() or p.suffix.lower() not in _VOICE_EXTS:
                    continue
                status = (cfg.BASE / "samples" / "voice_status.txt")
                try:
                    text, lang = _apply_voice_bytes(p.read_bytes(), p.name)
                    status.write_text(f"[{_timestamp()}] VOICE UPDATED <- {p.name}: {text} (prompt_lang={lang})\n", encoding="utf-8")
                except Exception as e:
                    log.error("voice drop failed for %s: %s", p.name, e)
                    status.write_text(f"[{_timestamp()}] FAILED {p.name}: {e}\n", encoding="utf-8")
                dest = DONE_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{p.name}"
                try:
                    os.replace(str(p), str(dest))
                except Exception:
                    pass
        except Exception as e:
            log.warning("voice drop scan error: %s", e)
        time.sleep(2.0)


@app.get("/api/voice")
def voice_info():
    dur = 0.0
    try:
        from process.wav_utils import decode_wav
        samples, rate = decode_wav(cfg.SOVITS_REF_AUDIO_PATH.read_bytes())
        dur = len(samples) / rate if rate else 0.0
    except Exception:
        pass
    return {
        "ref": cfg.SOVITS_REF_AUDIO_PATH.name,
        "duration_s": round(dur, 1),
        "prompt_text": cfg.SOVITS_PROMPT_TEXT,
        "prompt_lang": cfg.SOVITS_PROMPT_LANG,
        "drop_dir": str(DROP_DIR),
    }


@app.post("/api/voice/ref")
async def voice_set_ref(audio: UploadFile = File(...)):
    if not _stt_ready:
        raise HTTPException(status_code=503, detail="STT is still loading, try again in a moment")
    raw = await audio.read()
    text, lang = _apply_voice_bytes(raw, audio.filename or "mic.wav")
    return {"ok": True, "prompt_text": text, "prompt_lang": lang}


@app.post("/api/chat")
async def chat(audio: UploadFile = File(...), lang: str = Form("auto")):
    try:
        if lang in ("ru", "en") and japanese_tutor.active():
            log.info("tutor: explicit lang %r overrides active lesson; lesson exited", lang)
            japanese_tutor.reset()
        if not _stt_ready:
            raise HTTPException(status_code=503, detail="STT is still loading, try again in a moment")
        raw = await audio.read()

        from process.asr_func import asr_stt
        from process.wav_utils import decode_wav as _decode
        import numpy as _np
        try:
            _sp, _rate = _decode(raw)
            _frac = float((_np.abs(_sp) > 0.012).mean()) if len(_sp) else 0.0
        except Exception:
            _frac = 1.0
        log.info("chat lang=%s bytes=%s speech_frac=%.4f", lang, len(raw), _frac)

        if _frac < 0.002:
            short = "Didn't catch that, senpai~"
            short_ja = "ごめんね、聞き取れなかったよ～"
            return {"user_text": "", "assistant_text": short_ja if not lang or lang == "ja" else short,
                    "audio_base64": "", "lip_params": [], "mode": "chat", "action": None,
                    "japanese": "", "correction": "", "question": ""}

        stt_lang = "ja" if japanese_tutor.active() and lang not in ("ru", "en") else lang
        user_text = asr_stt.transcribe(raw, stt_lang)
        log.info("chat transcribed stt_lang=%s text=%r len=%s", stt_lang, user_text[:120], len(raw))

        if len(user_text.strip()) < 2:
            short = "Didn't catch that, senpai~"
            short_ja = "ごめんね、聞き取れなかったよ～"
            return {"user_text": "", "assistant_text": short_ja if stt_lang == "ja" else short,
                    "audio_base64": "", "lip_params": [], "mode": "chat", "action": None,
                    "japanese": "", "correction": "", "question": ""}

        tutor = japanese_tutor.handle(user_text)
        if tutor:
            return _tutor_response(tutor, user_text)

        from process.llm_funcs import llm_ollama
        try:
            assistant_text = llm_ollama.llm_response(user_text, lang)
        except Exception as e:
            log.error("LLM unavailable, canned reply (%s): %s", lang, e)
            assistant_text = (
                "Прости, сенпай~ мой мозг сейчас не со мной. Попробуй ещё раз через минутку~"
                if lang != "en" else
                "Sorry, senpai~ my brain is offline right now. Try again in a minute~"
            )

        from process.tts_func import tts_engine
        wav = tts_engine.synthesize(assistant_text, lang)

        return {
            "user_text": user_text,
            "assistant_text": assistant_text,
            "audio_base64": _audio_b64(wav),
            "lip_params": lip_sync.lip_params(wav) if wav else [],
            "mode": "chat",
            "action": None,
            "japanese": "",
            "correction": "",
            "question": "",
        }
    except HTTPException:
        raise
    except Exception as e:
        log.exception("chat request failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/tutor/text")
async def tutor_text(request: Request):
    """Text path (typed input). Routes into the tutor when a lesson starts/runs."""
    body = await request.json()
    text = (body.get("text") or "").strip()
    lang = body.get("lang") or "auto"
    if not text:
        raise HTTPException(status_code=422, detail="empty text")
    if lang in ("ru", "en") and japanese_tutor.active():
        log.info("tutor: explicit lang %r overrides active lesson; lesson exited", lang)
        japanese_tutor.reset()

    tutor = japanese_tutor.handle(text)
    if tutor:
        return _tutor_response(tutor, text)

    from process.llm_funcs import llm_ollama
    try:
        assistant_text = llm_ollama.llm_response(text, lang)
    except Exception as e:
        log.error("text LLM unavailable (%s): %s", lang, e)
        assistant_text = (
            "Прости, сенпай~ мой мозг сейчас не со мной. Попробуй ещё раз через минутку~"
            if lang != "en" else
            "Sorry, senpai~ my brain is offline right now. Try again in a minute~"
        )

    from process.tts_func import tts_engine
    wav = tts_engine.synthesize(assistant_text, lang)
    return {
        "user_text": text,
        "assistant_text": assistant_text,
        "audio_base64": _audio_b64(wav),
        "lip_params": lip_sync.lip_params(wav) if wav else [],
        "mode": "chat",
        "action": None,
        "japanese": "",
        "correction": "",
        "question": "",
    }