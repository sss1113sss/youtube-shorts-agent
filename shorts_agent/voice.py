"""Step 2 — narration + word timings for captions.

Engine 1: Kokoro (free, open-source, natural voice, runs locally — works on GitHub Actions).
Engine 2: Microsoft Edge neural voices (free, exact word timings, but often blocked on servers).
Engine 3: Piper (free, local, last resort).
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
TTS_ENGINE = os.getenv("TTS_ENGINE", "auto").lower()          # auto | kokoro | edge | piper
KOKORO_VOICE = os.getenv("KOKORO_VOICE", "af_heart")
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED", "1.05"))
KOKORO_DIR = Path(os.getenv("KOKORO_DIR", str(Path.home() / ".kokoro-models")))
KOKORO_FILES = {
    "kokoro-v1.0.int8.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
PIPER_VOICE = os.getenv("PIPER_VOICE", "en_US-ryan-high")
PIPER_DIR = Path(os.getenv("PIPER_DIR", str(Path.home() / ".piper-voices")))

_edge_broken = False
_kokoro_broken = False
_kokoro = None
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


def _kokoro_say(text: str, out_wav: Path, voice: str | None = None):
    global _kokoro
    import soundfile as sf
    from kokoro_onnx import Kokoro
    if _kokoro is None:
        KOKORO_DIR.mkdir(parents=True, exist_ok=True)
        for name, url in KOKORO_FILES.items():
            path = KOKORO_DIR / name
            if not path.exists():
                print(f"   downloading Kokoro file {name}…")
                import urllib.request
                tmp = path.with_suffix(".part")  # never leave (or cache) a half file
                for attempt in range(3):
                    try:
                        urllib.request.urlretrieve(url, tmp)
                        tmp.replace(path)
                        break
                    except Exception:
                        if attempt == 2:
                            raise
                        time.sleep(10 * (attempt + 1))
        _kokoro = Kokoro(str(KOKORO_DIR / "kokoro-v1.0.int8.onnx"), str(KOKORO_DIR / "voices-v1.0.bin"))
    samples, sr = _kokoro.create(text, voice=voice or KOKORO_VOICE, speed=KOKORO_SPEED,
                                 lang="en-us")
    sf.write(str(out_wav), samples, sr)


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


def _synthesize(text: str, voice: str, rate: str, workdir: Path, idx: int,
                kokoro_voice: str | None = None):
    """Returns (raw audio path, word timings or [])."""
    global _edge_broken, _kokoro_broken
    # auto: the human-sounding Edge neural voices first, then Kokoro, then Piper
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
        print("   → Edge voices unavailable: Kokoro for the rest of this video")
        _edge_broken = True
    if TTS_ENGINE in ("auto", "kokoro") and not _kokoro_broken:
        raw = workdir / f"voice_{idx}_kokoro.wav"
        try:
            _kokoro_say(text, raw, kokoro_voice)
            engines_used.add("kokoro")
            return raw, []
        except Exception as e:
            if TTS_ENGINE == "kokoro":
                raise
            print(f"   ! Kokoro failed ({type(e).__name__}: {e}); trying other voices")
            _kokoro_broken = True
    raw = workdir / f"voice_{idx}_raw.wav"
    _piper(text, raw)
    engines_used.add("piper")
    return raw, []


def narrate_scene(text: str, voice: str, rate: str, workdir: Path, idx: int,
                  kokoro_voice: str | None = None):
    """Returns (wav_path, duration, word_timings relative to scene start).
    kokoro_voice: a Kokoro voice for this line (dialogue videos give each character its own)."""
    raw, words = _synthesize(text, voice, rate, workdir, idx, kokoro_voice)
    wav = workdir / f"voice_{idx}.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
         "-af", f"apad=pad_dur={PAUSE_AFTER_SCENE}", "-ar", "48000", "-ac", "2", str(wav)],
        check=True)
    duration = probe_duration(wav)
    if not words:
        words = _even_timings(text, duration - PAUSE_AFTER_SCENE)
    return wav, duration, words
