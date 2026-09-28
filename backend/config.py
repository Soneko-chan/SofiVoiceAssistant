"""Load .env + character_config.yaml, resolve all paths. Rotating log -> %TEMP%\VPetVoiceAssistantWeb.log."""
import json
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import load_dotenv
import yaml

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

LOG_PATH = Path(os.environ.get("SOFI_LOG", Path(os.environ["TEMP"]) / "VPetVoiceAssistantWeb.log"))


def _setup_logging():
    logger = logging.getLogger("sofi")
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)
    handler = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    return logger


log = _setup_logging()

with open(BASE / "character_config.yaml", "r", encoding="utf-8") as f:
    char = yaml.safe_load(f)


# SOFI_DATA_ROOT: single root for all external model/voice assets (Voices/, Piper/, vosk-model-*).
# Relative paths in .env are resolved against it; absolute paths are used as-is.
DATA_ROOT = Path(os.environ.get("SOFI_DATA_ROOT", str(BASE.parent))).expanduser()


def _path(key, default=""):
    raw = (os.environ.get(key, default) or "").strip()
    if not raw:
        return Path("")
    p = Path(raw).expanduser()
    return p if p.is_absolute() else (DATA_ROOT / p)


# STT (sherpa-onnx whisper, offline int8)
WHISPER_ENCODER = _path("WHISPER_STT_ENCODER")
WHISPER_DECODER = _path("WHISPER_STT_DECODER")
WHISPER_TOKENS = _path("WHISPER_STT_TOKENS")
WHISPER_MEDIUM_ENCODER = _path("WHISPER_STT_MEDIUM_ENCODER")
WHISPER_MEDIUM_DECODER = _path("WHISPER_STT_MEDIUM_DECODER")
WHISPER_MEDIUM_TOKENS = _path("WHISPER_STT_MEDIUM_TOKENS")
STT_NUM_THREADS = int(os.environ.get("STT_NUM_THREADS", "4"))

# TTS primary (GPT-SoVITS) + fallback (Piper)
GPT_SOVITS_URL = os.environ.get("GPT_SOVITS_URL", "http://127.0.0.1:9880").rstrip("/")
# GPT-SoVITS idle sleep (minutes): its supervisor tree is stopped after this much
# inactivity to reclaim ~3.5 GB (torch fp32), and lazily re-spawned on the next
# EN/zh/ja/ko/yue request. 0 disables sleeping (always on).
SOVITS_IDLE_SLEEP_MIN = float(os.environ.get("SOVITS_IDLE_SLEEP_MIN", "15"))
# How long to wait for a sleeping GPT-SoVITS to come back before giving up to Piper.
SOVITS_SPIN_MAX_WAIT = float(os.environ.get("SOVITS_SPIN_MAX_WAIT", "120"))
# Voice identity sample lives INSIDE the repo (backend/samples, gitignored) -> resolve against BASE,
# NOT against SOFI_DATA_ROOT like the external models.
_raw_ref = (os.environ.get("SOVITS_REF_AUDIO_PATH", "samples/sofi_ref.wav") or "").strip()
SOVITS_REF_AUDIO_PATH = Path(_raw_ref).expanduser() if _raw_ref else Path("")
if SOVITS_REF_AUDIO_PATH and not SOVITS_REF_AUDIO_PATH.is_absolute():
    SOVITS_REF_AUDIO_PATH = BASE / SOVITS_REF_AUDIO_PATH
SOVITS_PROMPT_LANG = char["sovits_ping_config"].get("prompt_lang", "en")
SOVITS_PROMPT_TEXT = char["sovits_ping_config"].get("prompt_text", "")
SOVITS_TIMEOUT = float(os.environ.get("SOVITS_TIMEOUT", "330"))
# Pre-compile GPT-SoVITS models in the background so the FIRST EN chat is already fast.
GPT_SOVITS_WARMUP = os.environ.get("GPT_SOVITS_WARMUP", "1").lower() != "0"
PIPER_BIN = _path("PIPER_BIN")
PIPER_VOICE_RU = _path("PIPER_VOICE_RU")
PIPER_VOICE_EN = _path("PIPER_VOICE_EN")
PIPER_TIMEOUT = float(os.environ.get("PIPER_TIMEOUT", "60"))
# ffmpeg used to decode exotic mic/voice uploads; set SOFI_FFMPEG to an absolute path if not on PATH.
FFMPEG_BIN = os.environ.get("SOFI_FFMPEG", "ffmpeg")

# LLM (Ollama)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
# Keep idle model for a while so big GGUF (7b = ~4.7 GB) unloads between bursts.
# The pet's own .env pins it to '-1' (always loaded => instant first reply; freed on quit).
OLLAMA_KEEP_ALIVE = os.environ.get("OLLAMA_KEEP_ALIVE", "3m")
# Edition decides WHICH model is wired by default (version-specific distributions):
#   'tutor' -> the powerful model only (7b: quality for JA lessons + translations).
#   'base'  -> the light chat model only (4b: fast casual chit-chat).
# An explicit LLM_MODEL_ORDER=... in .env always wins over the per-edition default.
SOFI_EDITION = (os.environ.get("SOFI_EDITION", "base") or "base").strip().lower()
_EDITION_MODELS = {
    "tutor": ["qwen2.5:7b-instruct"],
    "base": ["qwen3:4b", "llama3.2:3b", "qwen2.5:7b-instruct"],
}
_LLM_ENV = (os.environ.get("LLM_MODEL_ORDER", "") or "").strip()
LLM_MODEL_ORDER = ([m.strip() for m in _LLM_ENV.split(",") if m.strip()]
                   if _LLM_ENV else _EDITION_MODELS.get(SOFI_EDITION, _EDITION_MODELS["base"]))
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.7"))
CONTEXT_TURNS = int(char.get("llm", {}).get("context_turns", 20))
HISTORY_FILE = BASE / char.get("history_file", "chat_history.json")
SYSTEM_PROMPT = char["presets"]["sofi"]["system_prompt"].strip()

# Japanese Teacher module (branch JapaneseTeacher)
TUTOR_HISTORY_FILE = Path(os.environ.get("TUTOR_HISTORY_FILE", str(BASE / "tutor_history.json")))
TUTOR_CONTEXT_TURNS = int(os.environ.get("TUTOR_CONTEXT_TURNS", "16"))

# Vosk wake (optional, runs in a SEPARATE process: wake_process.py + wake_supervisor.cmd)
WAKE_ENABLED = os.environ.get("WAKE_ENABLED", "false").lower() == "true"
WAKE_WORDS = [w.strip().lower() for w in os.environ.get("WAKE_WORDS", "sofi").split(",")]
VOSK_DIR = _path("VOSK_DIR", "")
WAKE_TOKEN = os.environ.get("WAKE_TOKEN", "")


_EXTERNAL = {
    "PIPER_BIN": PIPER_BIN,
    "PIPER_VOICE_RU": PIPER_VOICE_RU,
    "PIPER_VOICE_EN": PIPER_VOICE_EN,
    "WHISPER_STT_ENCODER": WHISPER_ENCODER,
    "WHISPER_STT_DECODER": WHISPER_DECODER,
    "WHISPER_STT_TOKENS": WHISPER_TOKENS,
    "VOSK_DIR": VOSK_DIR,
    "SOVITS_REF_AUDIO_PATH": SOVITS_REF_AUDIO_PATH,
}


def log_missing_assets():
    """Report external model/voice paths that are empty or missing on disk (first-run help)."""
    missing = []
    for k, v in _EXTERNAL.items():
        if not v.is_absolute() or not v.exists():
            missing.append(f"  {k}: {v}")
    if missing:
        log.warning(
            "MISSING ASSET PATHS (first run? check backend/.env + SOFI_DATA_ROOT, "
            "see README 'Assets you still need'):\n" + "\n".join(missing)
        )
    else:
        log.info("all external assets found (SOFI_DATA_ROOT=%s)", DATA_ROOT)


log_missing_assets()