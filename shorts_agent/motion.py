"""Animated fact card ("1958, FRESNO") for film and Ollie & Buddy episodes.

One object, one clear move (recipe "masked type" of the motion-effects skill): a paper card
settles into place, the letters rise from behind its edge one after another, a yellow marker
line draws under them and the small line follows. Then the card stays almost still.

Every frame is worked out from the time alone, so a card can start in one scene and carry on in
the next. Colours and timing: MOTION.md. PLATE_STYLE=simple brings back the plain card.
"""
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import Config

PAPER, INK, MARKER, RUST = (255, 246, 224), (29, 20, 8), (255, 212, 0), (138, 59, 18)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

TOP = 200              # card top in a 1920 px frame: above the faces, under the app's buttons
MARGIN = 60            # card to frame edge
ROOM = 40              # space around the card for the shadow and the settle
MIN_SHOW = 2.6         # seconds a card needs to be read
EXIT = 0.22            # a carried card leaves before the scene ends


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _out(x: float) -> float:
    return 1 - (1 - _clamp(x)) ** 3


def _settle(x: float) -> float:
    """Ease out with a very small overshoot (about 3 %)."""
    x = _clamp(x) - 1
    return 1 + 1.9 * x ** 3 + 0.9 * x ** 2


def _fit(text: str, size: int, smallest: int, width: int) -> ImageFont.FreeTypeFont:
    while size > smallest and ImageFont.truetype(FONT, size).getlength(text) > width:
        size -= 2
    return ImageFont.truetype(FONT, size)


@lru_cache(maxsize=4)
def _layout(big: str, small: str, width: int):
    inner = width - 2 * MARGIN - 80
    fb = _fit(big, 104, 20, inner)
    fs = _fit(small, 44, 18, inner)
    row = int(fb.size * 1.14)
    height = 30 + row + 26 + (int(fs.size * 1.3) + 8 if small else 0) + 24
    return fb, fs, row, height


def box_height(big: str, small: str, width: int) -> int:
    return _layout(big, small, width)[3] + 2 * ROOM


def frame(big: str, small: str, width: int, t: float, end: float | None = None) -> Image.Image:
    """The card at `t` seconds after it appeared. `end`: when it must be gone (None = stays)."""
    fb, fs, row, height = _layout(big, small, width)
    img = Image.new("RGBA", (width, height + 2 * ROOM), (0, 0, 0, 0))
    leave = _out((t - (end - EXIT)) / EXIT) if end is not None else 0.0
    alpha = _clamp(t / 0.12) * (1 - leave)
    if alpha <= 0:
        return img
    dy = round(34 * (1 - _settle(t / 0.42)) - 26 * leave)
    card = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    x0, y0, x1, y1 = MARGIN, ROOM, width - MARGIN, ROOM + height
    d.rounded_rectangle((x0 + 4, y0 + 10, x1 + 4, y1 + 10), 26, fill=(0, 0, 0, 90))
    d.rounded_rectangle((x0, y0, x1, y1), 26, fill=PAPER + (255,))

    # the big line: letters rise from behind a clean edge, left to right
    line = Image.new("RGBA", (width, row), (0, 0, 0, 0))
    ld = ImageDraw.Draw(line)
    total = fb.getlength(big)
    left = (width - total) / 2
    beat = min(0.03, 0.3 / max(len(big), 1))
    for n, ch in enumerate(big):
        up = _out((t - 0.12 - n * beat) / 0.34)
        if up > 0:
            ld.text((left + fb.getlength(big[:n]), row * (1 - up)), ch, font=fb, fill=INK + (255,))
    card.alpha_composite(line, (0, y0 + 26))

    # the marker line draws under it and keeps growing very slowly, so the hold is not frozen
    my = y0 + 26 + row + 8
    span = min(total + 24, x1 - x0 - 56)
    grow = _out((t - 0.4) / 0.4) * (0.94 + 0.06 * _clamp((t - 0.8) / 3.0))
    if grow > 0:
        mx = (width - span) / 2
        d.rounded_rectangle((mx, my, mx + max(span * grow, 10), my + 10), 5, fill=MARKER + (255,))

    if small:
        s = _out((t - 0.5) / 0.35)
        if s > 0:
            text = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(text).text((width / 2, my + 22 + 12 * (1 - s)), small, font=fs,
                                      fill=RUST + (round(255 * s),), anchor="ma")
            card.alpha_composite(text)
    if alpha < 1:
        card.putalpha(card.getchannel("A").point(lambda a: round(a * alpha)))
    if dy >= 0:
        img.alpha_composite(card, (0, dy))
    else:
        img.alpha_composite(card, (0, 0), (0, -dy))
    return img


def add_card(cfg: Config, clip: Path, plate: dict, out: Path, start: float = 0.0,
             end: float | None = None):
    """Draw the card over `clip`. `start`: seconds the card was already shown in earlier scenes."""
    from .media import probe_duration
    big = str(plate.get("big") or "").strip().upper()
    small = str(plate.get("small") or "").strip()
    seconds = probe_duration(clip)
    if end is not None:
        seconds = min(seconds, end - start)
    h = box_height(big, small, cfg.width)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(clip),
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{cfg.width}x{h}", "-r", str(cfg.fps),
           "-i", "-", "-filter_complex",
           f"[0:v][1:v]overlay=0:{round(TOP * cfg.height / 1920) - ROOM}:eof_action="
           f"{'pass' if end is not None else 'repeat'}[v]",
           "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
           "-pix_fmt", "yuv420p", str(out)]
    with open(out.with_suffix(".card.log"), "w+", encoding="utf-8") as log:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log)
        try:
            for n in range(max(round(seconds * cfg.fps), 1)):
                p.stdin.write(frame(big, small, cfg.width, start + n / cfg.fps, end).tobytes())
            p.stdin.close()
        except BrokenPipeError:
            pass
        except BaseException:
            p.kill()
            p.wait()
            raise
        if p.wait() != 0:
            log.seek(0)
            raise RuntimeError(f"fact card failed: {log.read()[-800:]}")
