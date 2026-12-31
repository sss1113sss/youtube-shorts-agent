"""Which video is due now? Makes the schedule survive skipped or late GitHub runs.

GitHub often skips or delays scheduled runs. So the workflow fires every hour, and each
run checks what should already be published today (Tashkent time) against what really
was published; it makes only what is missing. A skipped slot is caught up an hour later.
Uses only the standard library, so the cheap "gate" job can run it without installs.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=5))          # Asia/Tashkent, no daylight saving
# 2 Shorts a day at US peak viewing hours (user, 2026-12-27: "not 1 but 2 a day"; was 3 a day
# since 2026-12-18). Many near-identical uploads with almost no views make YouTube test new ones
# with even fewer viewers, so fewer, better videos. Tashkent time -> US time in winter:
#   04:17 -> 6:17 PM Eastern / 3:17 PM Pacific (evening peak on the East Coast)
#   21:17 -> 11:17 AM Eastern / 8:17 AM Pacific (lunch break on the East Coast)
# 17 and 7 hours apart, so each video gets its own test window in the feed.
# The video goes out about 20-30 minutes after the slot. From March to early November the US is
# on summer time, so the same slots land one hour later there, still inside the peak.
REGULAR_TIMES = ["04:17", "21:17"]   # old daily plan, kept for WEEKLY=0

# 2 quality videos a week (user, 2026-12-29: "пусть будут 2 видео в неделю но качественые"),
# after the Fon Baron analysis: 51 near-identical Shorts in 3 weeks got almost 0 views, while
# the channel we compared with posts 2-3 polished ~2-minute episodes a week.
# Tashkent Wednesday and Saturday 04:17 = Tuesday and Friday 6:17 PM Eastern (US evening peak).
WEEKLY = os.getenv("WEEKLY", "1").strip() not in ("0", "off", "no")
WEEK_SLOTS = {2: "04:17", 5: "04:17"}        # weekday (Mon=0) -> Tashkent time
# While data/paused.txt exists, nothing is published (the new format waits for the owner's yes).
PAUSE_FILE = Path(__file__).resolve().parent.parent / "data" / "paused.txt"
STORY_TIMES = ["13:17", "15:17", "17:17"]    # 3 cartoon parts on story days
STORY_GAP = timedelta(minutes=45)             # minimum gap between two story parts
DATA = Path(__file__).resolve().parent.parent / "data"


def _local(ts: str) -> datetime:
    return datetime.fromisoformat(ts).astimezone(TZ)


DAY_START = timedelta(hours=3)  # a late 23:17 video finished after midnight still counts for that day


def _day(t: datetime):
    return (t - DAY_START).date()


def _due(times: list[str], now: datetime) -> int:
    if now.hour < DAY_START.seconds // 3600:  # after midnight: still yesterday's plan, all due
        return len(times)
    return sum(1 for t in times if now.strftime("%H:%M") >= t)


def is_story_day(day) -> bool:
    every = int(os.getenv("STORY_EVERY_DAYS", "3") or 0)
    return every > 0 and day.toordinal() % every == 0


def decide(history: list[dict], series: dict | None, now: datetime | None = None) -> str:
    """'story', 'normal' or 'none'."""
    if PAUSE_FILE.exists():
        return "none"
    now = (now or datetime.now(timezone.utc)).astimezone(TZ)
    today = _day(now)
    published = [r for r in history if r.get("video_id") and r.get("created")
                 and _day(_local(r["created"])) == today]

    if is_story_day(today):
        done = series.get("done", 0) if series and series.get("date") == today.isoformat() else 0
        parts = [r for r in published if r.get("series")]
        last = max((_local(r["created"]) for r in parts), default=None)
        if done < 3 and done < _due(STORY_TIMES, now) and (last is None or now - last >= STORY_GAP):
            return "story"

    regular = [r for r in published if not r.get("series")]
    if WEEKLY:
        slot = WEEK_SLOTS.get(today.weekday())
        # an episode published by hand in the last 2 days takes this slot's place
        # (a holiday special, "special": true in history, does not: the weekly episode still comes)
        recent = [r for r in history if r.get("video_id") and r.get("created")
                  and not r.get("series") and not r.get("special")
                  and now - _local(r["created"]) < timedelta(days=2)]
        if slot and not regular and not recent and now.strftime("%H:%M") >= slot:
            return "normal"
        return "none"
    if len(regular) < min(len(REGULAR_TIMES), _due(REGULAR_TIMES, now)):
        return "normal"
    return "none"


def load() -> tuple[list[dict], dict | None]:
    hist = DATA / "history.json"
    ser = DATA / "series.json"
    history = json.loads(hist.read_text()) if hist.exists() else []
    series = json.loads(ser.read_text()) if ser.exists() else None
    return history, series


if __name__ == "__main__":
    print(decide(*load()))
