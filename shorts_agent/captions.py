"""Animated word-by-word captions (ASS format, burned in by ffmpeg/libass)."""
import re

WORDS_PER_LINE = 3
ACTIVE = r"{\c&H0000FFFF&\fscx112\fscy112}"   # yellow + slight pop
NORMAL = r"{\c&H00FFFFFF&\fscx100\fscy100}"


def _ts(sec: float) -> str:
    sec = max(sec, 0)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _clean(word: str) -> str:
    return word.replace("\\", "").replace("{", "(").replace("}", ")").upper()


def _chunks(words):
    """Group words into short lines, breaking after punctuation."""
    line = []
    for w in words:
        line.append(w)
        if len(line) >= WORDS_PER_LINE or re.search(r"[.!?,;:]$", w[2]):
            yield line
            line = []
    if line:
        yield line


def build_ass(words, width: int, height: int, font: str) -> str:
    """words: list of [start, end, text] with absolute times in seconds."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{font},86,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,1,0,1,7,3,2,70,70,620,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = list(_chunks(words))
    events = []
    for li, line in enumerate(lines):
        line_end = lines[li + 1][0][0] if li + 1 < len(lines) else line[-1][1] + 0.4
        for wi, (start, _end, _txt) in enumerate(line):
            end = line[wi + 1][0] if wi + 1 < len(line) else line_end
            text = " ".join(
                (ACTIVE if j == wi else NORMAL) + _clean(w[2]) for j, w in enumerate(line))
            events.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Main,,0,0,0,,{text}")
    return header + "\n".join(events) + "\n"
