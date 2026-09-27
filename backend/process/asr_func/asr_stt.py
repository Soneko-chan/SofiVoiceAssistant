"""sherpa-onnx whisper STT (local int8 models, offline).

Each language spawns its OWN full model copy in RAM, so recognizers are cached
with an LRU cap: only the last 2 used languages stay loaded.
"""
from collections import OrderedDict

import sherpa_onnx

from config import (STT_NUM_THREADS, WHISPER_DECODER, WHISPER_ENCODER, WHISPER_TOKENS,
                    WHISPER_MEDIUM_ENCODER, WHISPER_MEDIUM_DECODER, WHISPER_MEDIUM_TOKENS, log)
from process.wav_utils import decode_wav, resample_linear

_MAX_CACHE = 2            # primary whisper-small instances alive at once
_MAX_FALLBACK_CACHE = 1   # medium re-check is heavy; keep at most one

_recognizers = OrderedDict()
_fallback = OrderedDict()


def _make_model(encoder, decoder, tokens, language):
    lang_arg = "" if language == "auto" else language
    return sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(encoder),
        decoder=str(decoder),
        tokens=str(tokens),
        num_threads=STT_NUM_THREADS,
        language=lang_arg,
        task="transcribe",
    )


def _get(language):
    if language not in _recognizers:
        log.info("Loading STT %s (lang=%s)", WHISPER_TOKENS.stem, language)
        if len(_recognizers) >= _MAX_CACHE:
            _, dropped = _recognizers.popitem()  # evict least recently used (first in) copy
            log.info("STT cache full; evicted lang=%r to save RAM", dropped)
        _recognizers[language] = _make_model(WHISPER_ENCODER, WHISPER_DECODER, WHISPER_TOKENS, language)
    _recognizers.move_to_end(language)
    return _recognizers[language]


def _get_fallback(language):
    if not (WHISPER_MEDIUM_ENCODER and WHISPER_MEDIUM_DECODER and WHISPER_MEDIUM_TOKENS):
        return None
    if language not in _fallback:
        log.info("Loading STT %s (fallback, lang=%s)", WHISPER_MEDIUM_TOKENS.stem, language)
        if len(_fallback) >= _MAX_FALLBACK_CACHE:
            _fallback.popitem()
        _fallback[language] = _make_model(WHISPER_MEDIUM_ENCODER, WHISPER_MEDIUM_DECODER, WHISPER_MEDIUM_TOKENS, language)
    _fallback.move_to_end(language)
    return _fallback[language]


def init():
    _get("auto")
    log.info("STT ready")


def transcribe(wav_bytes, lang_hint="auto"):
    language = lang_hint if lang_hint in ("ru", "en", "ja", "auto", "") else "auto"
    samples, rate = decode_wav(wav_bytes)
    samples = resample_linear(samples, rate, 16000)
    text = _decode_with(_get(language), samples)
    stripped = text.strip()
    if len(stripped) < 2:
        fallback = _get_fallback(language)
        if fallback is not None:
            log.info("short STT result (%r), retrying with fallback model", stripped)
            text = _decode_with(fallback, samples)
    return text.strip()


def _decode_with(recognizer, samples):
    stream = recognizer.create_stream()
    stream.accept_waveform(16000, samples.tolist())
    recognizer.decode_stream(stream)
    return stream.result.text