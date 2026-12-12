"""What to make today: a rotating rubric, or (every few days) a 3-part cartoon story."""
import json
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

# name, niche for the writer, visual style, YouTube category id
RUBRICS = [
    # Dialogue episodes (Buddy believes, Ollie checks). All education category (27).
    ("habits", "Everyday habits: things almost everyone does every day without knowing "
               "why, or that work differently than people think", "cartoon", "27"),
    ("labels", "Labels and names: product names, package words and symbols that make people "
               "believe something the product does not actually promise", "cartoon", "27"),
    ("marketing", "Marketing tricks: well-documented sales and pricing tricks shops and ads use "
                  "on everyday shoppers (decoy prices, fake urgency, packaging)", "cartoon", "27"),
    ("food", "Food myths: popular beliefs about food and cooking versus what science shows",
     "cartoon", "27"),
    ("body", "Body myths: popular beliefs about the human body versus well-established science "
             "(safe, general facts only)", "cartoon", "27"),
    ("money", "Money traps: everyday spending habits and offers that quietly cost more than "
              "people think (general facts, no investment advice)", "cartoon", "27"),
    ("mind", "Mind tricks: well-studied psychology effects that fool everyone in daily life",
     "cartoon", "27"),
    ("origins", "Origins of everyday things: the surprising true history behind ordinary "
                "objects and traditions people take for granted", "cartoon", "27"),
    ("tech", "Tech myths: popular beliefs about phones, computers and the internet versus "
             "how they really work", "cartoon", "27"),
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
