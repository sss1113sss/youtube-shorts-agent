"""Step 4 — montage: scene clips + narration + music + captions -> final vertical MP4."""
import os
import random
from pathlib import Path

from .config import Config
from .media import run

GRADIENTS = [("0x0f172a", "0x4c1d95"), ("0x111827", "0x0e7490"),
             ("0x1c1917", "0x9a3412"), ("0x022c22", "0x1e3a8a")]


def make_scene_clip(cfg: Config, source: Path | None, duration: float, out: Path):
    vf = (f"scale={cfg.width}:{cfg.height}:force_original_aspect_ratio=increase,"
          f"crop={cfg.width}:{cfg.height},fps={cfg.fps},setsar=1,"
          f"eq=brightness=-0.06:saturation=1.05")  # slightly darker so captions pop
    if source and source.exists() and source.suffix.lower() in (".jpg", ".jpeg", ".png"):
        _picture_clip(cfg, source, duration, out)
        return
    if source and source.exists():
        inputs = ["-stream_loop", "-1", "-i", str(source)]
        try:  # a short AI clip: slow it down (up to 1.4x) before it has to loop
            from .media import probe_duration
            slow = min(1.4, max(1.0, duration / probe_duration(source)))
            if slow > 1.01:
                vf = f"setpts={slow:.3f}*PTS," + vf
        except Exception:
            pass
    else:
        c0, c1 = random.choice(GRADIENTS)
        inputs = ["-f", "lavfi", "-i",
                  f"gradients=s={cfg.width}x{cfg.height}:r={cfg.fps}:c0={c0}:c1={c1}:speed=0.015"]
    run(["ffmpeg", "-y", *inputs, "-t", f"{duration:.3f}", "-vf", vf, "-an",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(out)])


def _picture_clip(cfg: Config, picture: Path, duration: float, out: Path):
    """Bring a still illustration to life: slow zoom + drift (Ken Burns effect)."""
    frames = max(int(duration * cfg.fps), 1)
    w, h = cfg.width, cfg.height
    zoom_in = random.random() < 0.6
    z = f"1+0.18*on/{frames}" if zoom_in else f"1.18-0.18*on/{frames}"
    drift = random.choice(["0", f"(iw-iw/zoom)*on/{frames}", f"(iw-iw/zoom)*(1-on/{frames})"])
    x = f"iw/2-(iw/zoom/2)" if drift == "0" else drift
    vf = (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
          f"zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={cfg.fps},"
          f"setsar=1,eq=saturation=1.1")
    run(["ffmpeg", "-y", "-i", str(picture), "-vf", vf, "-frames:v", str(frames), "-an",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(out)])


CHARACTER_DIR = Path(__file__).resolve().parent.parent / "assets" / "characters"


def add_speaker(cfg: Config, clip: Path, speaker: str, out: Path):
    """Put the speaking character (600x700 card with name tag) on the scene, gently bobbing
    as if talking. The picture behind stays the illustration of what is being said."""
    card = CHARACTER_DIR / f"{speaker}.png"
    if not card.exists():
        clip.replace(out)
        return
    w = int(cfg.width * 0.5)  # 540 px wide card
    run(["ffmpeg", "-y", "-i", str(clip), "-i", str(card), "-filter_complex",
         f"[1:v]scale={w}:-1,format=rgba[c];"
         f"[0:v][c]overlay=x=(W-w)/2:y=H*0.53+14*abs(sin(t*7)):eval=frame[v]",
         "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
         "-pix_fmt", "yuv420p", str(out)])


def assemble(cfg: Config, workdir: Path, scene_clips: list[Path], voice_wavs: list[Path],
             ass_file: Path, out: Path, badge: bool = True, sfx: Path | None = None,
             duo: bool = False):
    # 1) join scene videos and narration
    (workdir / "videos.txt").write_text("".join(f"file '{p.name}'\n" for p in scene_clips))
    (workdir / "voices.txt").write_text("".join(f"file '{p.name}'\n" for p in voice_wavs))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "videos.txt", "-c", "copy",
         "video.mp4"], cwd=workdir)
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "voices.txt", "-c", "copy",
         "narration.wav"], cwd=workdir)

    # 2) optional background music from assets/music
    tracks = sorted(cfg.music_dir.glob("*.mp3")) + sorted(cfg.music_dir.glob("*.m4a"))
    inputs = ["-i", "video.mp4", "-i", "narration.wav"]
    if tracks:
        inputs += ["-stream_loop", "-1", "-i", str(random.choice(tracks).resolve())]
        audio = (f"[2:a]volume={cfg.music_volume}[m];"
                 f"[1:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    else:
        audio = "[1:a]anull[a]"
    if duo:
        # Ollie & Buddy (user, 12-29: "music quieter, the voice like the What If agent"): the
        # voice is brought to a steady loudness first, the music sits ~25 dB under it, and the
        # whole mix ends at -15 LUFS like the What If videos.
        vol = float(os.getenv("DUO_MUSIC_VOLUME", "0.05"))
        audio = ("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[vn];"
                 + (f"[2:a]volume={vol}[m];[vn][m]amix=inputs=2:duration=first:"
                    f"dropout_transition=0:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[a]"
                    if tracks else "[vn]loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[a]"))
    if sfx is not None and sfx.exists():         # pops and a register bell on the number badges
        sfx_index = inputs.count("-i")
        inputs += ["-i", sfx.name]
        audio = audio.replace("[a]", "[pre]") + (
            f";[pre][{sfx_index}:a]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")

    # 3) burn captions, add the owl mascot badge (top-left; not in dialogue videos, where
    #    Ollie is on screen anyway), mix audio, encode for YouTube
    if badge:
        from shorts_agent.mascot import owl_png
        owl_index = inputs.count("-i")
        inputs += ["-i", owl_png(workdir).name]
        video = (f"[0:v]subtitles={ass_file.name}[s];[{owl_index}:v]format=rgba[o];"
                 f"[s][o]overlay=40:120[v]")
    else:
        video = f"[0:v]subtitles={ass_file.name}[v]"
    run(["ffmpeg", "-y", *inputs, "-filter_complex",
         f"{video};{audio}",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
         "-movflags", "+faststart", str(out.resolve())], cwd=workdir)


BADGE_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def add_badge(cfg: Config, clip: Path, text: str, out: Path):
    """A year / counter / amount label in the top-left corner ("2005", "TRADE #5")."""
    if not text or not Path(BADGE_FONT).exists():
        clip.replace(out)
        return
    tf = out.with_suffix(".badge.txt")
    tf.write_text(text.replace("->", "→"), encoding="utf-8")
    fs = 64 if len(text) <= 8 else 52
    run(["ffmpeg", "-y", "-i", str(clip), "-vf",
         f"drawtext=fontfile={BADGE_FONT}:textfile={tf}:fontsize={fs}:fontcolor=0x2b1d0e:"
         f"box=1:boxcolor=0xF6E7C1@0.96:boxborderw=22:x=70:y=250:"
         f"alpha='min(t/0.25,1)'",
         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
         str(out)])


def add_plate(cfg: Config, clip: Path, plate: dict, out: Path, start: float = 0.0,
              end: float | None = None):
    """The key fact as an on-screen card: animated (motion.py), or the plain card below if that
    fails or PLATE_STYLE=simple. A card carried over from the scene before (start > 0) is only
    drawn animated."""
    if os.getenv("PLATE_STYLE", "animated").strip().lower() != "simple" and plate.get("big"):
        try:
            from .motion import add_card
            add_card(cfg, clip, plate, out, start, end)
            return
        except Exception as e:
            print(f"   (animated card failed, plain card instead: {type(e).__name__}: {e})")
    if start > 0:
        clip.replace(out)
        return
    _plain_plate(cfg, clip, plate, out)


def _plain_plate(cfg: Config, clip: Path, plate: dict, out: Path):
    """The key fact as a big on-screen card (film episodes): a bold line and a small line in
    a light box in the upper third, fading in."""
    big, small = str(plate.get("big") or "").upper(), str(plate.get("small") or "")
    if not big or not Path(BADGE_FONT).exists():
        clip.replace(out)
        return
    tb, ts = out.with_suffix(".big.txt"), out.with_suffix(".small.txt")
    tb.write_text(big, encoding="utf-8")
    ts.write_text(small, encoding="utf-8")
    fb = 78 if len(big) <= 14 else 62
    fade = "alpha='min(t/0.3,1)'"
    vf = (f"drawbox=x=60:y=300:w=iw-120:h={190 if small else 130}:color=0xFFF6E0@0.95:t=fill:"
          f"enable='gte(t,0.15)',"
          f"drawtext=fontfile={BADGE_FONT}:textfile={tb}:fontsize={fb}:fontcolor=0x1d1408:"
          f"x=(w-text_w)/2:y=330:{fade}")
    if small:
        vf += (f",drawtext=fontfile={BADGE_FONT}:textfile={ts}:fontsize=40:fontcolor=0x8a3b12:"
               f"x=(w-text_w)/2:y=330+{fb}+16:{fade}")
    run(["ffmpeg", "-y", "-i", str(clip), "-vf", vf, "-an", "-c:v", "libx264", "-preset",
         "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(out)])
