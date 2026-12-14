"""OpenRouter video: turns each scene picture into a short animated cartoon clip.

Set OPENROUTER_API_KEY (GitHub secret). Default model x-ai/grok-imagine-video-1.5-lite at 480p:
2 cents per second of clip + 1 cent per picture, so a fully animated 60 s Short is about $1.3.
Before each clip the key's remaining credit is checked; when it runs out (or the service is busy)
the scene keeps its AI picture with camera motion, so the video is still finished and published.

Settings (all optional):
  OPENROUTER_VIDEO_MODEL     x-ai/grok-imagine-video-1.5-lite
  OPENROUTER_VIDEO_RES       480p
  OPENROUTER_ANIMATE         1      (0 = pictures only)
  OPENROUTER_ANIMATE_EVERY   1      (2 = animate every 2nd scene, half the cost)
  OPENROUTER_MAX_CLIP_SECONDS 8     (a clip is slowed / looped to fill a longer scene)
  OPENROUTER_RESERVE_USD     0      (credit never spent on video)
"""
import base64
import math
import os
import time
from pathlib import Path

import requests

BASE = "https://openrouter.ai/api/v1"
MOTION = ("2D cartoon animation in the same hand-drawn storybook style, characters move "
          "naturally and expressively, gentle camera motion, keep the drawing style, no text")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def key() -> str:
    return _env("OPENROUTER_API_KEY")


def enabled() -> bool:
    return bool(key())


def _h() -> dict:
    return {"Authorization": f"Bearer {key()}"}


def credit_left() -> float | None:
    """Remaining USD: the key's own limit if it has one, else the account's credits."""
    try:
        k = requests.get(f"{BASE}/key", headers=_h(), timeout=30).json()["data"]
        if k.get("limit_remaining") is not None:
            return float(k["limit_remaining"])
        c = requests.get(f"{BASE}/credits", headers=_h(), timeout=30).json()["data"]
        return float(c["total_credits"]) - float(c["total_usage"])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None


class Animator:
    def __init__(self):
        self.on = enabled() and _env("OPENROUTER_ANIMATE", "1").lower() not in (
            "0", "off", "no", "false")
        self.model = _env("OPENROUTER_VIDEO_MODEL", "x-ai/grok-imagine-video-1.5-lite")
        self.res = _env("OPENROUTER_VIDEO_RES", "480p")
        self.every = max(1, int(_env("OPENROUTER_ANIMATE_EVERY", "1")))
        self.max_s = int(_env("OPENROUTER_MAX_CLIP_SECONDS", "8"))
        self.reserve = float(_env("OPENROUTER_RESERVE_USD", "0"))
        self.per_s, self.per_img = self._prices() if self.on else (None, 0.0)
        self.busy, self.count, self.spent = 0, 0, 0.0
        if self.on and self.per_s is None:
            print(f"   OpenRouter: no price for {self.model} {self.res}, animation off")
            self.on = False

    def _prices(self) -> tuple[float | None, float]:
        try:
            for m in requests.get(f"{BASE}/videos/models", timeout=30).json()["data"]:
                if m["id"] == self.model:
                    p = m.get("pricing_skus") or {}
                    cents = (p.get(f"cents_per_video_output_second_{self.res}")
                             or p.get("cents_per_video_output_second"))
                    usd = (float(cents) / 100 if cents else
                           float(p.get(f"duration_seconds_{self.res}")
                                 or p.get("duration_seconds") or "nan"))
                    img = float(p.get("cents_per_image_input", 0)) / 100
                    return (None if math.isnan(usd) else usd), img
        except (requests.RequestException, ValueError, KeyError):
            pass
        return None, 0.0

    def describe(self) -> str:
        return (f"OpenRouter {self.model} {self.res} (${self.per_s:.2f}/s, "
                f"credit ${credit_left() or 0:.2f})" if self.on else "off")

    def seconds_for(self, scene_seconds: float) -> int:
        # slow motion stretches a clip up to 1.4x, so a shorter (cheaper) clip is enough
        return max(1, min(self.max_s, math.ceil(scene_seconds / 1.4)))

    def animate(self, picture: Path, action: str, scene_seconds: float, out: Path) -> bool:
        if not self.on:
            return False
        self.count += 1
        if (self.count - 1) % self.every:
            return False
        secs = self.seconds_for(scene_seconds)
        cost = secs * self.per_s + self.per_img
        left = credit_left()
        if left is not None and left - self.reserve < cost:
            print(f"   OpenRouter credit ${left:.2f} < ${cost:.2f}: pictures only from here "
                  "(top up to animate)")
            self.on = False
            return False
        img = "data:image/jpeg;base64," + base64.b64encode(picture.read_bytes()).decode()
        body = {"model": self.model, "prompt": f"{action.strip().rstrip('.')}. {MOTION}"[:3000],
                "duration": secs, "resolution": self.res, "aspect_ratio": "9:16",
                "generate_audio": False,
                "frame_images": [{"type": "image_url", "image_url": {"url": img},
                                  "frame_type": "first_frame"}]}
        try:
            r = requests.post(f"{BASE}/videos", headers=_h(), json=body, timeout=120)
        except requests.RequestException as e:
            print(f"  ! OpenRouter video error: {type(e).__name__}")
            return self._failed()
        if r.status_code not in (200, 201, 202):
            print(f"  ! OpenRouter video HTTP {r.status_code}: {r.text[:200]}")
            if r.status_code in (401, 402, 403):
                self.on = False
            return self._failed()
        job = r.json()
        print(f"   animating {secs}s clip ({self.model} {self.res}, ~${cost:.2f})…")
        return self._wait(job, out)

    def _wait(self, job: dict, out: Path, limit: int = 900) -> bool:
        poll = job.get("polling_url") or f"{BASE}/videos/{job.get('id')}"
        if poll.startswith("/"):
            poll = "https://openrouter.ai" + poll
        t0 = time.time()
        while time.time() - t0 < limit:
            time.sleep(8)
            try:
                job = requests.get(poll, headers=_h(), timeout=60).json()
            except (requests.RequestException, ValueError):
                continue
            status = str(job.get("status", "")).lower()
            if status in ("failed", "cancelled", "expired"):
                print(f"  ! OpenRouter video job {status}: {str(job.get('error'))[:200]}")
                return self._failed()
            if status == "completed":
                urls = job.get("unsigned_urls") or job.get("urls") or []
                if not urls:
                    return self._failed()
                url = urls[0] if urls[0].startswith("http") else "https://openrouter.ai" + urls[0]
                try:
                    with requests.get(url, headers=_h(), stream=True, timeout=300) as dl:
                        dl.raise_for_status()
                        with open(out, "wb") as fh:
                            for part in dl.iter_content(1 << 20):
                                fh.write(part)
                except requests.RequestException as e:
                    print(f"  ! OpenRouter video download error: {type(e).__name__}")
                    return self._failed()
                cost = (job.get("usage") or {}).get("cost")
                if cost:
                    self.spent += float(cost)
                if out.exists() and out.stat().st_size > 10_000:
                    self.busy = 0
                    return True
                return self._failed()
        print("  ! OpenRouter video: timed out")
        return self._failed()

    def _failed(self) -> bool:
        self.busy += 1
        if self.busy >= 2:
            print("   OpenRouter video is not answering: AI pictures with camera motion for the "
                  "rest of this video")
            self.on = False
        return False
