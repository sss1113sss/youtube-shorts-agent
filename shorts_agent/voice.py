"""Step 2 — narration + word timings for captions.

Engine 1: Microsoft Edge neural voices (free, best quality, gives exact word timings).
Engine 2: Piper (free, runs locally, used automatically when Edge is blocked,
          which often happens on cloud servers such as GitHub Actions).
"""
import asyncio
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

import edge_tts

from .media import probe_duration

PAUSE_AFTER_SCENE = 0.25  # seconds of silence between scenes
TTS_ENGINE = os.getenv("TTS_ENGINE", "auto").lower()          # auto | edge | piper
PIPER_VOICE = os.getenv("PIPER_VOICE", "en_US-ryan-high")
PIPER_DIR = Path(os.getenv("PIPER_DIR", str(Path.home() / ".piper-voices")))

_edge_broken = False
_piper_voice = None
engines_used: set[str] = set()   # which engines voiced the current video


async def _edge(text: str, voice: str, rate: str, out_mp3: Path):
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


def _piper(text: str, out_wav: Path):
    global _piper_voice
    from piper_tts import PiperVoice, SynthesisConfig
    if _piper_voice is None:
        model = PIPER_DIR / f"{PIPER_VOICE}.onnx"
        if not model.exists():
            print(f"   downloading Piper voice {PIPER_VOICE}…")
            PIPER_DIR.mkdir(parents=True, exist_ok=True)
            subprocess.run([sys.executable, "-m", "piper_tts.download_voices", PIPER_VOICE,
                            "--download-dir", str(PIPER_DIR)], check=True)
        _piper_voice = PiperVoice.load(str(model))
    with wave.open(str(out_wav), "wb") as wf:
        _piper_voice.synthesize_wav(text, wf, syn_config=SynthesisConfig(length_scale=0.92))


def _even_timings(text: str, duration: float):
    """When the engine gives no word timings: spread words by character length."""
    tokens = text.split()
    total = sum(len(t) + 1 for t in tokens) or 1
    t, out = 0.0, []
    for tok in tokens:
        d = duration * (len(tok) + 1) / total
        out.append([t, t + d, tok])
        t += d
    return out


def _synthesize(text: str, voice: str, rate: str, workdir: Path, idx: int):
    """Returns (raw audio path, word timings or [])."""
    global _edge_broken
    if TTS_ENGINE in ("auto", "edge") and not _edge_broken:
        mp3 = workdir / f"voice_{idx}.mp3"
        for attempt in range(3):
            try:
                words = asyncio.run(_edge(text, voice, rate, mp3))
                if mp3.exists() and mp3.stat().st_size > 0:
                    engines_used.add("edge")
                    return mp3, words
            except Exception as e:  # network / blocking problems
                print(f"   ! Edge TTS failed ({type(e).__name__}), attempt {attempt + 1}/3")
                time.sleep(3 * (attempt + 1))
        if TTS_ENGINE == "edge":
            raise RuntimeError("Edge TTS is unavailable")
        print("   → switching to Piper voice for the rest of this video")
        _edge_broken = True
    raw = workdir / f"voice_{idx}_raw.wav"
    _piper(text, raw)
    engines_used.add("piper")
    return raw, []


def narrate_scene(text: str, voice: str, rate: str, workdir: Path, idx: int):
    """Returns (wav_path, duration, word_timings relative to scene start)."""
    raw, words = _synthesize(text, voice, rate, workdir, idx)
    wav = workdir / f"voice_{idx}.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
         "-af", f"apad=pad_dur={PAUSE_AFTER_SCENE}", "-ar", "48000", "-ac", "2", str(wav)],
        check=True)
    duration = probe_duration(wav)
    if not words:
        words = _even_timings(text, duration - PAUSE_AFTER_SCENE)
    return wav, duration, words
