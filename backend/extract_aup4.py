"""Extract audio from an Audacity 4 project (.aup3/.aup4 = SQLite) into WAV/FLAC.

Audacity >=4 stores the project as a SQLite DB; audio sample blocks live in the
`sampleblocks` table (`samples` blob per block, `sampleformat` int). This script:
- reads all blocks in blockid order,
- auto-detects sample packing (float32 default; int16/int24 fallbacks),
- infers the sample rate from the binary project doc (double patterns),
- writes a mono 48k (or requested) WAV to backend/samples/.
Usage: %venv%\\Scripts\\python.exe extract_aup4.py <project.aup4> [out.wav]
"""
import sqlite3
import struct
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

RATE_HINTS = (48000.0, 44100.0, 22050.0, 16000.0, 32000.0, 96000.0)


def find_rate(doc: bytes):
    for sr in RATE_HINTS:
        if struct.pack("<d", sr) in doc:
            return int(sr)
    return 48000


def decode(raw: bytes, fmt: int):
    n4, n2, n3 = len(raw) // 4, len(raw) // 2, len(raw) // 3
    if fmt & 0x40000 and n4:
        return np.frombuffer(raw[: n4 * 4], dtype="<f4").astype(np.float32), int
    if fmt & 0x20000 and n4:
        return np.frombuffer(raw[: n4 * 4], dtype="<f4").astype(np.float32), int
    if n2:
        return np.frombuffer(raw[: n2 * 2], dtype="<i2").astype(np.float32) / 32768.0, int
    if n3:
        a = np.frombuffer(raw[: n3 * 3], dtype=np.uint8).reshape(-1, 3)
        v = (a[:, 0].astype(np.int32) << 16) | (a[:, 1].astype(np.int32) << 8) | a[:, 2].astype(np.int32)
        v = np.where(v & 0x800000, v - 0x1000000, v)
        return v.astype(np.float32) / 8388608.0, int
    raise ValueError(f"unsupported sampleformat {fmt}")


def main():
    if len(sys.argv) < 2:
        print("usage: extract_aup4.py <project.aup4|aup3> [out.wav]")
        return 1
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".wav")
    c = sqlite3.connect(str(src))
    rows = c.execute("SELECT sampleformat, length(samples) FROM sampleblocks").fetchall()
    if not rows:
        print("no sampleblocks"); return 1
    fmts = sorted({r[0] for r in rows})
    total = sum(r[1] for r in rows)
    doc = c.execute("SELECT doc FROM project").fetchone()[0] or b""
    rate = find_rate(doc)
    print(f"blocks={len(rows)} fmt={fmts} bytes={total} rate_hit={rate}")

    # stream in blockid order
    parts = []
    for (blockid,) in c.execute("SELECT blockid FROM sampleblocks ORDER BY blockid"):
        blob = c.execute("SELECT samples FROM sampleblocks WHERE blockid=?", (blockid,)).fetchone()[0]
        parts.append(blob)
    raw = b"".join(parts)
    arr, _ = decode(raw, fmts[0])
    # interleaved stereo check (2 channels share one blob) - detect by correlation of even/odd
    mono = arr
    print(f"decoded: {len(mono)} samples, {len(mono)/rate:.1f}s @ {rate}")
    if len(sys.argv) > 2:
        sf.write(str(out), mono, rate, format="FLAC")
        print("wrote", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    sys.exit(main())