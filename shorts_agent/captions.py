"""Animated word-by-word captions (ASS format, burned in by ffmpeg/libass)."""
import os
import re

WORDS_PER_LINE = 3
ACTIVE = r"{\c&H0000FFFF&\fscx112\fscy112}"   # yellow + small pop
# Small captions low on screen, so they don't cover the animation. CAPTION_SIZE / CAPTION_MARGIN
# (pixels from the bottom of a 1920 px frame) can be changed without touching the code.
CAPTION_SIZE = int(os.getenv("CAPTION_SIZE", "60"))
CAPTION_MARGIN = int(os.getenv("CAPTION_MARGIN", "170"))
NORMAL = r"{\c&H00FFFFFF&\fscx100\fscy100}"


def _ts(sec: float) -> str:
    sec = max(sec, 0)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _clean(word: str) -> str:
    return word.replace("\\", "").replace("{", "(").replace("}", ")").upper()


LINE_GAP = float(os.getenv("CAPTION_LINE_GAP", "0.25"))


def _chunks(words):
    """Group words into short lines, breaking after punctuation."""
    line = []
    for w in words:
        # Never let one line run across a pause, a new scene or a new speaker: the word
        # timings of a voice carry no punctuation, so "low. Let us" would stay one line.
        if line and (w[0] - line[-1][1] > LINE_GAP or w[3:4] != line[-1][3:4]):
            yield line
            line = []
        line.append(w)
        if len(line) >= WORDS_PER_LINE or re.search(r"[.!?,;:]$", w[2]):
            yield line
            line = []
    if line:
        yield line


HOOK_SECONDS = 2.6
TITLE_SECONDS = 1.8   # the episode name of an Ollie & Buddy episode
# The big hook text of the first seconds sits in the lower part of the frame, just above the
# captions (user, 12-20: "lower it"). HOOK_MARGIN = pixels from the bottom of a 1920 px frame.
HOOK_MARGIN = int(os.getenv("HOOK_MARGIN", "420"))


def _hook_text(text: str) -> str:
    """Hook title shown big at the top for the first seconds (eye-catching first frame)."""
    words = _clean(text).rstrip(".").split()
    lines, line = [], []
    for w in words:
        line.append(w)
        if len(" ".join(line)) > 16:
            lines.append(" ".join(line))
            line = []
    if line:
        lines.append(" ".join(line))
    return r"\N".join(lines[:3])


def build_ass(words, width: int, height: int, font: str, hook: str | None = None,
              dialogue: bool = False, film: bool = False, title_card: str | None = None) -> str:
    """words: list of [start, end, text] (or [start, end, text, ass_colour] in dialogue videos,
    where the spoken word lights up in the speaker's colour) with absolute times in seconds.
    Captions sit small at the bottom, below the speaking character."""
    margin = int(os.getenv("CAPTION_MARGIN_FILM", "430")) if film else CAPTION_MARGIN
    if title_card:   # Ollie & Buddy episodes: captions low, off the heroes' faces (user, 12-29)
        margin = int(os.getenv("CAPTION_MARGIN_DUO", "210"))
    if film:
        hook = None            # the film opens with a scene, not with a title card
    if title_card:             # Ollie & Buddy episodes: the episode's name, big, on the first
        hook = title_card      # frames (the frame YouTube and viewers see first in the feed)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hook,{font},96,&H0000E5FF,&H0000E5FF,&H00000000,&H90000000,1,0,0,0,100,100,1,0,1,9,4,2,60,60,{HOOK_MARGIN},1
Style: Title,{font},118,&H0000E5FF,&H0000E5FF,&H00101010,&H90000000,1,0,0,0,100,100,1,0,1,10,5,8,70,70,330,1
Style: Main,{font},{CAPTION_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,1,0,0,0,100,100,1,0,1,5,2,2,60,60,{margin},1
Style: Talk,{font},{CAPTION_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,1,0,0,0,100,100,1,0,1,5,2,2,60,60,{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # The big hook text stays until the narrator has said line 1 (at least HOOK_SECONDS, at most
    # 4 s), and the small word captions wait until it is gone: the same words twice on the first
    # frame (yellow title + white captions under it) made the opening look cluttered.
    hook_end = HOOK_SECONDS
    if title_card:
        hook_end = TITLE_SECONDS
    elif hook and words:
        n = len(_clean(hook).split())
        if 0 < n <= len(words):
            hook_end = min(max(HOOK_SECONDS, float(words[n - 1][1]) + 0.2), 4.0)
    lines = list(_chunks(words))
    events = []
    for li, line in enumerate(lines):
        if hook and not title_card and line[-1][1] <= hook_end + 0.05:
            continue                      # said while the hook text is on screen
        line_end = lines[li + 1][0][0] if li + 1 < len(lines) else line[-1][1] + 0.4
        for wi, word in enumerate(line):
            start = max(word[0], hook_end) if hook and not title_card else word[0]
            end = line[wi + 1][0] if wi + 1 < len(line) else line_end
            if end <= start:
                continue
            active = ACTIVE if len(word) < 4 else (r"{\c" + word[3] + r"\fscx112\fscy112}")
            text = " ".join(
                (active if j == wi else NORMAL) + _clean(w[2]) for j, w in enumerate(line))
            style = "Talk" if dialogue else "Main"
            events.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},{style},,0,0,0,,{text}")
    if hook:
        # pops in (scale 130% -> 100% in 0.18 s) so the very first frame already moves
        events.insert(0, f"Dialogue: 1,{_ts(0)},{_ts(hook_end)},{'Title' if title_card else 'Hook'},,0,0,0,,"
                         r"{\fad(0,200)\fscx130\fscy130\t(0,180,\fscx100\fscy100)}"
                         + _hook_text(hook))
    return header + "\n".join(events) + "\n"
