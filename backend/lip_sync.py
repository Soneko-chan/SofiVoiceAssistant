"""numpy RMS envelope -> [{t, mouth_open 0..1}] (no librosa)."""
import numpy as np

from process.wav_utils import decode_wav


def lip_params(wav_bytes, window_ms=30, hop_ms=15, floor=0.15):
    if not wav_bytes:
        return []
    samples, rate = decode_wav(wav_bytes)
    if len(samples) == 0:
        return []
    win = max(1, int(rate * window_ms / 1000))
    hop = max(1, int(rate * hop_ms / 1000))
    lo_ref, hi_ref = 1e-4, 0.5
    out = []
    for start in range(0, len(samples), hop):
        chunk = samples[start:start + win]
        rms = float(np.sqrt(np.mean(chunk ** 2)) + 1e-9)
        level = (np.log10(rms) - np.log10(lo_ref)) / (np.log10(hi_ref) - np.log10(lo_ref))
        mouth = max(floor, min(1.0, level))
        out.append({"t": round(start / rate, 3), "mouth_open": round(mouth, 3)})
    return out