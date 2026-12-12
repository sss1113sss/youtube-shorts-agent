"""Proven ideas: titles of Shorts in the same niche that already got millions of views.

Advice used here (from a creator with 15M subscribers): take ideas that already went viral
(10M+ views) and adapt them in your own way instead of guessing.
Uses the YouTube Data API key (YT_API_KEY) when it is set; otherwise reads the daily list
that the stats workflow of the public site repo saves (stats/viral.json).
Quietly returns [] when nothing is available, so a video is never blocked by this.
"""
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

VIRAL_JSON = "https://raw.githubusercontent.com/sss1113sss/sss1113sss.github.io/main/stats/viral.json"

SEARCH_TERMS = {
    "space": "space facts",
    "animals": "animal facts",
    "ocean": "deep ocean facts",
    "science": "science facts explained",
    "body": "human body facts",
    "history": "history facts",
    "inventions": "invention history facts",
    "wonders": "amazing places on earth",
    "mysteries": "unsolved mysteries",
}


def _api(path: str, key: str, **params) -> dict:
    params["key"] = key
    url = f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r)


def viral_examples(rubric: str, min_views: int = 1_000_000, limit: int = 10) -> list[str]:
    """['<title> — 23.4M views', ...] for popular English Shorts on this rubric's subject."""
    key = os.getenv("YT_API_KEY", "")
    term = SEARCH_TERMS.get(rubric)
    if not term:
        return []
    if not key:
        try:
            with urllib.request.urlopen(VIRAL_JSON, timeout=20) as r:
                return list(json.load(r).get("rubrics", {}).get(rubric, []))[:limit]
        except Exception as e:
            print(f"   (viral examples unavailable: {type(e).__name__})")
            return []
    try:
        since = (datetime.now(timezone.utc) - timedelta(days=730)).strftime("%Y-%m-%dT%H:%M:%SZ")
        found = _api("search", key, part="id", q=f"{term} #shorts", type="video",
                     videoDuration="short", order="viewCount", relevanceLanguage="en",
                     publishedAfter=since, maxResults=25)
        ids = [i["id"]["videoId"] for i in found.get("items", []) if i.get("id", {}).get("videoId")]
        if not ids:
            return []
        vids = _api("videos", key, part="snippet,statistics", id=",".join(ids)).get("items", [])
        rows = []
        for v in vids:
            views = int(v.get("statistics", {}).get("viewCount", 0))
            if views >= min_views:
                rows.append((views, v["snippet"]["title"]))
        rows.sort(reverse=True)
        return [f"{t} — {n / 1e6:.1f}M views" for n, t in rows[:limit]]
    except Exception as e:  # never block a video because of this
        print(f"   (viral examples unavailable: {type(e).__name__})")
        return []
