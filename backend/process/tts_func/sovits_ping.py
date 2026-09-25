"""GPT-SoVITS client (exact riko payload). PRIMARY TTS: http://127.0.0.1:9880/tts."""
import time

import requests

import config as cfg
from config import GPT_SOVITS_URL, SOVITS_TIMEOUT, log

_last_probe = 0.0
_cache_ok = False


def ready(max_age=5.0):
    """Server considered ready if the root route answers fast (any status)."""
    global _last_probe, _cache_ok
    now = time.time()
    if now - _last_probe < max_age:
        return _cache_ok
    _last_probe = now
    try:
        requests.get(f"{GPT_SOVITS_URL}/", timeout=2)
        _cache_ok = True
    except Exception:
        _cache_ok = False
    return _cache_ok


def synthesize(text, text_lang):
    payload = {
        "text": text,
        "text_lang": text_lang,
        "ref_audio_path": str(cfg.SOVITS_REF_AUDIO_PATH),
        "prompt_text": cfg.SOVITS_PROMPT_TEXT,
        "prompt_lang": cfg.SOVITS_PROMPT_LANG,
    }
    r = requests.post(f"{GPT_SOVITS_URL}/tts", json=payload, timeout=SOVITS_TIMEOUT)
    r.raise_for_status()
    data = r.content
    if len(data) < 1024:
        log.warning("sovits returned suspiciously small audio (%d bytes)", len(data))
        raise ValueError("sovits audio too small")
    return data