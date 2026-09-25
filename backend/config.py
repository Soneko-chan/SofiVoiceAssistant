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


def _path(key, default=""):
    return Path(os.environ.get(key, default)).expanduser()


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
SOVITS_REF_AUDIO_PATH = _path("SOVITS_REF_AUDIO_PATH")
SOVITS_PROMPT_LANG = char["sovits_ping_config"].get("prompt_lang", "en")
SOVITS_PROMPT_TEXT = char["sovits_ping_config"].get("prompt_text", "")
SOVITS_TIMEOUT = float(os.environ.get("SOVITS_TIMEOUT", "330"))
PIPER_BIN = _path("PIPER_BIN")
PIPER_VOICE_RU = _path("PIPER_VOICE_RU")
PIPER_VOICE_EN = _path("PIPER_VOICE_EN")
PIPER_TIMEOUT = float(os.environ.get("PIPER_TIMEOUT", "60"))

# LLM (Ollama)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
LLM_MODEL_ORDER = [m.strip() for m in os.environ.get("LLM_MODEL_ORDER", "llama3.2:3b,llama3.2:1b").split(",") if m.strip()]
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.7"))
CONTEXT_TURNS = int(char.get("llm", {}).get("context_turns", 20))
HISTORY_FILE = BASE / char.get("history_file", "chat_history.json")
SYSTEM_PROMPT = char["presets"]["sofi"]["system_prompt"].strip()

# Vosk wake (optional, runs in a SEPARATE process: wake_process.py + wake_supervisor.cmd)
WAKE_ENABLED = os.environ.get("WAKE_ENABLED", "false").lower() == "true"
WAKE_WORDS = [w.strip().lower() for w in os.environ.get("WAKE_WORDS", "sofi").split(",")]
VOSK_DIR = _path("VOSK_DIR", "")
WAKE_TOKEN = os.environ.get("WAKE_TOKEN", "")