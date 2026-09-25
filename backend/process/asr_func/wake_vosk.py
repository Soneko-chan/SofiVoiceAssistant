"""Optional Vosk wake-word listener on the server mic (gate: WAKE_ENABLED=true)."""
import json
import queue
import sounddevice as sd
from vosk import KaldiRecognizer, Model

from config import VOSK_DIR, WAKE_WORDS, log

_events = queue.Queue()
_listener = None


def start():
    global _listener
    if _listener is not None:
        return
    model = Model(str(VOSK_DIR))
    rec = KaldiRecognizer(model, 16000)

    def callback(indata, frames, time_info, status):
        if status:
            log.warning("wake mic status: %s", status)
        if rec.AcceptWaveform(bytes(indata)):
            text = json.loads(rec.Result()).get("text", "").lower().strip()
            if text:
                log.info("wake heard: %s", text)
                if any(w in text for w in WAKE_WORDS):
                    _events.put({"woken": True, "command": text})

    _listener = sd.InputStream(samplerate=16000, channels=1, dtype="int16", callback=callback)
    _listener.start()
    log.info("wake listener started (words=%s)", WAKE_WORDS)


def poll():
    if _listener is None:
        start()
    try:
        return _events.get(block=False)
    except queue.Empty:
        return {"woken": False, "command": ""}