"""Decode WAV bytes -> (float32 mono np array, sample_rate); resample + duration helpers."""
import io
import wave

import numpy as np


def decode_wav(data):
    with io.BytesIO(data) as buf, wave.open(buf, "rb") as w:
        channels = w.getnchannels()
        rate = w.getframerate()
        width = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width == 2:
        a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        a = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 1:
        a = (np.frombuffer(raw, dtype="<u1").astype(np.float32) - 128.0) / 128.0
    else:
        a = np.frombuffer(raw, dtype="<f4").astype(np.float32)
    if channels > 1:
        a = a.reshape(-1, channels).mean(axis=1)
    return a.astype(np.float32), rate


def resample_linear(a, src_rate, dst_rate=16000):
    if src_rate == dst_rate or len(a) < 2:
        return a
    n_out = int(round(len(a) * dst_rate / src_rate))
    return np.interp(np.linspace(0, len(a) - 1, n_out), np.arange(len(a)), a).astype(np.float32)


def duration_sec(a, rate):
    return round(len(a) / rate, 3) if rate else 0.0