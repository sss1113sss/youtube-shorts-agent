"""Step 2 — narration with free Microsoft Edge neural voices + word timings for captions."""
import asyncio
import subprocess
from pathlib import Path

import edge_tts

from .media import probe_duration

PAUSE_AFTER_SCENE = 0.25  # seconds of silence between scenes


async def _synthesize(text: str, voice: str, rate: str, out_mp3: Path):
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:  # older edge-tts versions emit WordBoundary by default
        comm = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append([start, start + chunk["duration"] / 1e7, chunk["text"]])
    return words


def _even_timings(text: str, duration: float):
    """Fallback when the TTS gives no word timings: spread words by character length."""
    tokens = text.split()
    total = sum(len(t) + 1 for t in tokens) or 1
    t, out = 0.0, []
    for tok in tokens:
        d = duration * (len(tok) + 1) / total
        out.append([t, t + d, tok])
        t += d
    return out


def narrate_scene(text: str, voice: str, rate: str, workdir: Path, idx: int):
    """Returns (wav_path, duration, word_timings relative to scene start)."""
    mp3 = workdir / f"voice_{idx}.mp3"
    wav = workdir / f"voice_{idx}.wav"
    words = asyncio.run(_synthesize(text, voice, rate, mp3))
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3),
         "-af", f"apad=pad_dur={PAUSE_AFTER_SCENE}", "-ar", "48000", "-ac", "2", str(wav)],
        check=True)
    duration = probe_duration(wav)
    if not words:
        words = _even_timings(text, duration - PAUSE_AFTER_SCENE)
    return wav, duration, words
