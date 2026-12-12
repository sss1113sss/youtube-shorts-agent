"""What to make today: a rotating rubric, or (every few days) a 3-part cartoon story."""
import json
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

# name, niche for the writer, visual style, YouTube category id
RUBRICS = [
    ("space", "Space and astronomy: mind-blowing, accurate facts about planets, stars, "
              "black holes and space missions", "cartoon", "28"),
    ("animals", "Amazing animals: surprising real abilities and behaviors of animals", "cartoon", "15"),
    ("ocean", "The deep ocean: strange sea creatures and secrets of the sea", "cartoon", "15"),
    ("science", "Everyday science: why everyday things work the way they do, "
                "explained simply (physics, chemistry, weather)", "cartoon", "28"),
    ("body", "Your brain and body: surprising, well-established facts about how humans "
             "think, feel and work", "cartoon", "27"),
    ("history", "History in cartoons: fun, accurate stories about ancient civilizations, "
                "explorers and turning points of world history", "cartoon", "27"),
    ("inventions", "Inventions: the surprising origin stories of everyday objects and "
                   "famous inventions", "cartoon", "28"),
    ("wonders", "Wonders of the world: the biggest, deepest, oldest and strangest real places "
                "on Earth", "cartoon", "19"),
    ("mysteries", "Real mysteries: well-documented unsolved puzzles and strange events, "
                  "told carefully without conspiracy claims", "cartoon", "27"),
]

STORY_CATEGORY = "1"  # Film & Animation
SERIES_FILE = Path(__file__).resolve().parent.parent / "data" / "series.json"


def today() -> str:
    # The channel's day is the Tashkent day (UTC+5), the same one shorts_agent/slots.py uses.
    return datetime.now(timezone(timedelta(hours=5))).date().isoformat()


def is_story_day(date: str | None = None) -> bool:
    every = int(os.getenv("STORY_EVERY_DAYS", "3") or 0)
    if every <= 0:
        return False
    d = datetime.fromisoformat(date or today()).date()
    return d.toordinal() % every == 0


def pick_rubric(history: list[dict]) -> tuple[str, str, str, str]:
    """A rubric not used recently; ties broken at random, so every day is different."""
    recent = [h.get("rubric") for h in history if h.get("rubric")]
    last_seen = {name: -1 for name, *_ in RUBRICS}
    for i, name in enumerate(recent):
        if name in last_seen:
            last_seen[name] = i
    oldest = min(last_seen.values())
    pool = [r for r in RUBRICS if last_seen[r[0]] == oldest]
    return random.choice(pool)


def load_series() -> dict | None:
    if SERIES_FILE.exists():
        return json.loads(SERIES_FILE.read_text())
    return None


def save_series(series: dict):
    SERIES_FILE.parent.mkdir(parents=True, exist_ok=True)
    SERIES_FILE.write_text(json.dumps(series, indent=2, ensure_ascii=False))
