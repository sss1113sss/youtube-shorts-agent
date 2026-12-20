"""Small synthesized sound effects (no files, no licences): a soft pop when a number badge appears
and a cash-register bell on the last one (the payoff). The money Shorts that broke out in
December 2026 put coin and register sounds on every number. SFX=0 switches them off."""
import os
import random
import wave
from pathlib import Path

import numpy as np

SR = 48000


def enabled() -> bool:
    return os.getenv("SFX", "1").strip().lower() not in ("0", "off", "false", "no")


def _pop(rng):
    n = int(0.09 * SR)
    t = np.arange(n) / SR
    f = rng.uniform(520, 760)
    return np.sin(2 * np.pi * (f + 900 * np.exp(-t * 40)) * t) * np.exp(-t * 45) * 0.5


def _ding():
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    s = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((1568, 0.6), (2349, 0.3), (3136, 0.15)))
    return s * np.exp(-t * 5) * 0.45


def track(total: float, events: list[tuple[float, str]], out: Path, volume: float = 0.35) -> Path:
    """events: (seconds, 'pop' | 'ding'). Writes a stereo 16-bit WAV as long as the video."""
    rng = random.Random(7)
    buf = np.zeros(int(total * SR) + 1, dtype=np.float64)
    for t, kind in events:
        s = _ding() if kind == "ding" else _pop(rng)
        a = int(max(0.0, t) * SR)
        if a >= len(buf):
            continue
        s = s[:len(buf) - a]
        buf[a:a + len(s)] += s
    pcm = (np.clip(buf * volume, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.repeat(pcm, 2).tobytes())
    return out
