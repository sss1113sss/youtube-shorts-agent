"""Step 3 — stock footage for each scene (free APIs), with a gradient fallback.

Sources, tried in order (only those with a key in the environment):
  - Pixabay  (PIXABAY_API_KEY) — free key at https://pixabay.com/api/docs/
  - Pexels   (PEXELS_API_KEY)  — free key at https://www.pexels.com/api/
Vertical clips are preferred; horizontal ones are cropped to 9:16 during montage.
"""
import os
from pathlib import Path

import requests

PEXELS_URL = "https://api.pexels.com/videos/search"
PIXABAY_URL = "https://pixabay.com/api/videos/"


def _download(url: str, out: Path):
    with requests.get(url, stream=True, timeout=120) as dl:
        dl.raise_for_status()
        with open(out, "wb") as fh:
            for part in dl.iter_content(1 << 20):
                fh.write(part)


def _queries(query: str):
    words = query.split()
    yield query
    if len(words) > 2:
        yield " ".join(words[:2])
    if len(words) > 1:
        yield words[-1]


# ---------- Pixabay ----------
def _pixabay(query: str, key: str, out: Path, used_ids: set, min_duration: float) -> bool:
    for q in _queries(query):
        try:
            r = requests.get(PIXABAY_URL, timeout=30, params={
                "key": key, "q": q[:100], "video_type": "film", "safesearch": "true",
                "per_page": 30, "order": "popular"})
            r.raise_for_status()
        except requests.RequestException as e:
            print(f"  ! Pixabay error for '{q}': {e}")
            return False
        hits = [h for h in r.json().get("hits", []) if h["id"] not in used_ids]
        # vertical first, then long enough, then most popular (API order)
        hits.sort(key=lambda h: (_is_vertical(h), h.get("duration", 0) >= min_duration),
                  reverse=True)
        for h in hits:
            variant = _pixabay_variant(h)
            if not variant:
                continue
            _download(variant["url"], out)
            used_ids.add(h["id"])
            return True
    return False


def _is_vertical(hit: dict) -> bool:
    v = hit.get("videos", {}).get("medium") or {}
    return v.get("height", 0) > v.get("width", 1)


def _pixabay_variant(hit: dict) -> dict | None:
    videos = hit.get("videos", {})
    for size in ("large", "medium", "small"):
        v = videos.get(size) or {}
        if v.get("url") and min(v.get("width", 0), v.get("height", 0)) >= 720:
            return v
    return None


# ---------- Pexels ----------
def _pexels_file(video: dict) -> dict | None:
    files = [f for f in video.get("video_files", [])
             if f.get("width") and f.get("height") and f["height"] > f["width"]
             and f["height"] >= 1280 and f.get("file_type") == "video/mp4"]
    if not files:
        return None
    return min(files, key=lambda f: abs(f["height"] - 1920))


def _pexels(query: str, key: str, out: Path, used_ids: set, min_duration: float) -> bool:
    for q in _queries(query):
        try:
            r = requests.get(PEXELS_URL, headers={"Authorization": key}, timeout=30,
                             params={"query": q, "orientation": "portrait", "size": "medium",
                                     "per_page": 15})
            r.raise_for_status()
        except requests.RequestException as e:
            print(f"  ! Pexels error for '{q}': {e}")
            return False
        videos = sorted(r.json().get("videos", []),
                        key=lambda v: v.get("duration", 0) >= min_duration, reverse=True)
        for v in videos:
            if v["id"] in used_ids:
                continue
            f = _pexels_file(v)
            if not f:
                continue
            _download(f["link"], out)
            used_ids.add(v["id"])
            return True
    return False


def fetch_clip(query: str, pexels_key: str, out: Path, used_ids: set, min_duration: float) -> bool:
    """Download one clip for the query. Returns False if nothing suitable was found."""
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    try:
        if pixabay_key and _pixabay(query, pixabay_key, out, used_ids, min_duration):
            return True
        if pexels_key and _pexels(query, pexels_key, out, used_ids, min_duration):
            return True
    except requests.RequestException as e:
        print(f"  ! download failed: {e}")
    return False
