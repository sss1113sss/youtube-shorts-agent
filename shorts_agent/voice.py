"""Step 2 — narration + word timings for captions.

Engine 1: Kokoro (free, open-source, natural voice, runs locally — works on GitHub Actions).
Engine 2: Microsoft Edge neural voices (free, exact word timings, but often blocked on servers).
Engine 3: Piper (free, local, last resort).
"""
import asyncio
import re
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


async def _edge(text: str, voice: str, rate: str, out_mp3: Path, pitch: str = "+0Hz"):
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    except TypeError:  # older edge-tts versions emit WordBoundary by default
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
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
                kokoro_voice: str | None = None, pitch: str = "+0Hz"):
    """Returns (raw audio path, word timings or [])."""
    global _edge_broken, _kokoro_broken
    # auto: the human-sounding Edge neural voices first, then Kokoro, then Piper
    if TTS_ENGINE in ("auto", "edge") and not _edge_broken:
        mp3 = workdir / f"voice_{idx}.mp3"
        # The Edge service now and then closes a connection before any audio (a check on
        # 2026-12-29: the same voice failed, then worked a minute later). So more, slower tries
        # before the whole video falls back to Kokoro.
        tries = int(os.getenv("EDGE_TRIES", "10"))
        for attempt in range(tries):
            try:
                words = asyncio.run(_edge(text, voice, rate, mp3, pitch))
                if mp3.exists() and mp3.stat().st_size > 0:
                    engines_used.add("edge")
                    return mp3, words
            except Exception as e:  # network / blocking problems
                print(f"   ! Edge TTS failed ({type(e).__name__}), attempt {attempt + 1}/{tries}")
                time.sleep(min(6 * (attempt + 1), 40))
        if TTS_ENGINE == "edge" or os.getenv("EDGE_REQUIRED", "").strip() in ("1", "true", "yes"):
            # Ollie & Buddy episodes: better no video this hour (the next hourly run tries again)
            # than an episode in the robotic spare voice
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
                  kokoro_voice: str | None = None, pitch: str | None = None):
    """Returns (wav_path, duration, word_timings relative to scene start).
    kokoro_voice: a Kokoro voice for this line (dialogue videos give each character its own)."""
    raw, words = _synthesize(text, voice, rate, workdir, idx, kokoro_voice, pitch or "+0Hz")
    wav = workdir / f"voice_{idx}.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
         "-af", f"apad=pad_dur={PAUSE_AFTER_SCENE}", "-ar", "48000", "-ac", "2", str(wav)],
        check=True)
    duration = probe_duration(wav)
    if not words:
        words = _even_timings(text, duration - PAUSE_AFTER_SCENE)
    return wav, duration, words


def _pieces(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def narrate_script(texts: list[str], voice: str, rate: str, workdir: Path, start_index: int = 0,
                   tries: int = 3, tag: str = "full", pad_last: bool = False,
                   pitch: str = "+0Hz"):
    """Read the whole script in ONE Edge call (one narrator), then cut it into scenes.

    Line-by-line synthesis restarts the intonation on every sentence and adds a fixed pause,
    which makes the narrator sound like a robot. One pass keeps natural pacing between
    sentences. Returns the same list as narrate_scene for every scene, or None when Edge is
    not available or its word timings cannot be matched to the scenes (the caller then voices
    line by line as before)."""
    if TTS_ENGINE not in ("auto", "edge") or _edge_broken:
        return None
    mp3 = workdir / f"voice_{tag}.mp3"
    words = None
    for attempt in range(tries):
        try:
            words = asyncio.run(_edge(" ".join(t.strip() for t in texts), voice, rate, mp3, pitch))
            break
        except Exception as e:
            print(f"   ! Edge TTS (whole script) failed ({type(e).__name__}), attempt {attempt + 1}/{tries}")
            time.sleep(min(6 * (attempt + 1), 40))
    if not words or not mp3.exists():
        return None
    # match Edge's word timings to scenes by counting normalized word pieces
    need = [len(_pieces(t)) for t in texts]
    tokens = [(s, e, len(_pieces(w))) for s, e, w in words]
    if sum(need) != sum(n for _, _, n in tokens):
        print("   (whole-script timings did not match the text: voicing line by line)")
        return None
    spans, i = [], 0
    for n in need:
        got, first = 0, i
        while got < n and i < len(tokens):
            got += tokens[i][2]
            i += 1
        if got != n:
            print("   (whole-script timings did not match the scenes: voicing line by line)")
            return None
        spans.append((first, i))
    total = probe_duration(mp3)
    cuts = [0.0]
    for (a, b), (c, _) in zip(spans, spans[1:]):
        cuts.append((words[b - 1][1] + words[c][0]) / 2)    # middle of the pause between scenes
    cuts.append(total)
    out = []
    for k, ((a, b), start, end) in enumerate(zip(spans, cuts, cuts[1:])):
        wav = workdir / f"voice_{start_index + k}.wav"
        pad = ["-af", f"apad=pad_dur={PAUSE_AFTER_SCENE}"] if pad_last and k == len(spans) - 1 else []
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ss", f"{start:.3f}",
                        "-to", f"{end:.3f}", *pad, "-ar", "48000", "-ac", "2", str(wav)], check=True)
        dur = probe_duration(wav)
        scene_words = [[s - start, e - start, w] for s, e, w in words[a:b]]
        out.append((wav, dur, scene_words))
    engines_used.add("edge")
    return out
