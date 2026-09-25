"""Piper CLI fallback TTS: --output_raw -> int16 PCM -> wav bytes (rate from voice .onnx.json)."""
import io
import json
import struct
import subprocess
from pathlib import Path

from config import PIPER_BIN, PIPER_TIMEOUT, PIPER_VOICE_EN, PIPER_VOICE_RU, log


def _pcm_to_wav(pcm, rate):
    buf = io.BytesIO()
    n = len(pcm)
    buf.write(struct.pack("<4sI4s4sIHHIIHH4sI",
                          b"RIFF", 36 + n, b"WAVE", b"fmt ", 16, 1, 1, rate, rate * 2, 2, 16, b"data", n))
    buf.write(pcm)
    return buf.getvalue()


def _sample_rate(voice_path):
    j = Path(voice_path).with_suffix(".onnx.json")
    try:
        with open(j, "r", encoding="utf-8") as f:
            return int(json.load(f)["audio"]["sample_rate"])
    except Exception:
        return 22050


def synthesize(text, lang="ru"):
    voice = PIPER_VOICE_RU if lang == "ru" else PIPER_VOICE_EN
    rate = _sample_rate(voice)
    proc = subprocess.run(
        [str(PIPER_BIN), "--model", str(voice), "--output_raw"],
        input=text.encode("utf-8"), stdout=subprocess.PIPE, timeout=PIPER_TIMEOUT,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"piper failed rc={proc.returncode}")
    return _pcm_to_wav(proc.stdout, rate)