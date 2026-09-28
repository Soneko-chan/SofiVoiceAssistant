"""TTS dispatch. Language routing: RU(cyrillic) -> Piper; en/zh/ja/yue/ko -> GPT-SoVITS PRIMARY with Piper auto-fallback."""
import re
import time

from config import log

SOFITS_LANGS = {"zh", "ja", "ko", "yue"}

_CAST = [
    (re.compile(r"\*{1,2}([^*\n]+)\*{1,2}"), r"\1"),
    (re.compile(r"_{1,2}([^_\n]+)_{1,2}"), r"\1"),
    (re.compile(r"`+"), " "),
    (re.compile(r"(?m)^\s*[#]{1,6}\s*"), ""),
    (re.compile(r"(?m)^\s*[-*•·]\s*"), ""),
    (re.compile(r"\[[A-Z][A-Za-z_ \-]{1,40}\]:?"), " "),
    (re.compile(r"(?<=\s)[-–—*_~•·]{1,3}(?=\s)"), " "),
    (re.compile(r"\s*[*_~#]\s*"), " "),
    (re.compile(r"\s+"), " "),
]

_last_backend = "none"
_last_latency = 0.0


def _tts_clean(text):
    """Strip markdown/formatting glyphs that TTS would read literally ('-' '*' '**' bullets, labels)."""
    if not text:
        return text
    for pat, rep in _CAST:
        text = pat.sub(rep, text)
    return text.strip(" -")


def detect_lang(text):
    """Crude script detector for the reply text."""
    if any("\u0400" <= ch <= "\u04FF" for ch in text):
        return "ru"
    if any("\uac00" <= ch <= "\ud7af" for ch in text):
        return "ko"
    if any("\u3040" <= ch <= "\u30ff" for ch in text):
        return "ja"
    if any("\u4E00" <= ch <= "\u9FFF" for ch in text):
        return "zh"
    return "en"


def _route(text, hint):
    hint = (hint or "auto").lower()
    if hint in SOFITS_LANGS or hint == "en":
        return hint, None          # GPT-SoVITS lang token
    if hint == "ru":
        return None, "ru"          # Piper ru
    detected = detect_lang(text)   # auto
    if detected == "ru":
        return None, "ru"
    return detected, None


def _sovits(text, sovits_lang):
    global _last_backend, _last_latency
    from process.tts_func import sovits_ping
    from process.tts_func import sovits_service
    try:
        if not sovits_ping.ready():
            # GPT-SoVITS sleeps after SOVITS_IDLE_SLEEP_MIN of no use (~3.5 GB freed);
            # re-spawn it lazily so the SAME voice answers instead of a Piper swap.
            if not sovits_service.ensure_up():
                raise RuntimeError("GPT-SoVITS not running")
        t0 = time.time()
        out = sovits_ping.synthesize(text, sovits_lang)
        sovits_service.notify_used()
        _last_latency = time.time() - t0
        _last_backend = "gptsovits"
        return out
    except Exception as e:
        log.warning("sovits failed (%s); fell back to piper en", e)
        return _piper(text, "en")


def _piper(text, piper_lang):
    global _last_backend, _last_latency
    from process.tts_func import tts_piper
    try:
        t0 = time.time()
        out = tts_piper.synthesize(text, piper_lang)
        _last_latency = time.time() - t0
        _last_backend = "piper"
        return out
    except Exception as e:
        log.error("piper %s failed: %s", piper_lang, e)
        return None


def synthesize(text, lang_hint="auto"):
    text = _tts_clean(text or "")
    if not text:
        return None
    sovits_lang, piper_lang = _route(text, lang_hint)
    if piper_lang:
        return _piper(text, piper_lang)
    return _sovits(text, sovits_lang)


def get_active_backend():
    return _last_backend


def latency():
    return _last_latency