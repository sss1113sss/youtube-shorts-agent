"""Step 3 — vertical stock footage from Pexels (free API), with a gradient fallback."""
from pathlib import Path

import requests

PEXELS_URL = "https://api.pexels.com/videos/search"


def _best_file(video: dict) -> dict | None:
    files = [f for f in video.get("video_files", [])
             if f.get("width") and f.get("height") and f["height"] > f["width"]
             and f["height"] >= 1280 and f.get("file_type") == "video/mp4"]
    if not files:
        return None
    # closest to 1920 tall without being huge
    return min(files, key=lambda f: abs(f["height"] - 1920))


def fetch_clip(query: str, api_key: str, out: Path, used_ids: set, min_duration: float) -> bool:
    """Download one portrait clip for the query. Returns False if nothing suitable found."""
    if not api_key:
        return False
    for q in (query, " ".join(query.split()[:2])):  # retry with a broader query
        try:
            r = requests.get(PEXELS_URL, headers={"Authorization": api_key}, timeout=30,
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
            f = _best_file(v)
            if not f:
                continue
            with requests.get(f["link"], stream=True, timeout=120) as dl:
                dl.raise_for_status()
                with open(out, "wb") as fh:
                    for part in dl.iter_content(1 << 20):
                        fh.write(part)
            used_ids.add(v["id"])
            return True
    return False
