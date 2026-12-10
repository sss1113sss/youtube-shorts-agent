"""Stop publishing once the channel reaches its subscriber goal.

Uses a read-only YouTube Data API key (YT_API_KEY). The channel is detected from any
video the agent has already uploaded, so no channel ID needs to be configured.
"""
import os

import requests

API = "https://www.googleapis.com/youtube/v3"


def subscriber_count(history: list[dict]) -> int | None:
    key = os.getenv("YT_API_KEY", "").strip()
    video_ids = [h["video_id"] for h in history if h.get("video_id")]
    if not key or not video_ids:
        return None
    try:
        v = requests.get(f"{API}/videos", timeout=30,
                         params={"part": "snippet", "id": video_ids[-1], "key": key}).json()
        channel_id = v["items"][0]["snippet"]["channelId"]
        c = requests.get(f"{API}/channels", timeout=30,
                         params={"part": "statistics", "id": channel_id, "key": key}).json()
        stats = c["items"][0]["statistics"]
        if stats.get("hiddenSubscriberCount"):
            print("  ! subscriber count is hidden on the channel, cannot check the goal")
            return None
        return int(stats["subscriberCount"])
    except (requests.RequestException, KeyError, IndexError, ValueError) as e:
        print(f"  ! could not read subscriber count: {e}")
        return None


def goal_reached(history: list[dict]) -> bool:
    goal = int(os.getenv("SUBSCRIBER_GOAL", "1000") or 0)
    if goal <= 0:
        return False
    subs = subscriber_count(history)
    if subs is None:
        return False
    print(f"👥 Subscribers: {subs} / {goal}")
    return subs >= goal
