"""Pollinations video: the cheapest way to animate the scene pictures, with the key the agent
already has (POLLINATIONS_TOKEN, the same one that draws the pictures).

Default model bytedance/seedance-1-pro-fast at 480p: ~1 cent per second of clip, about half of
OpenRouter's Grok Lite, with comparable or better motion. A 3 s clip costs ~3 cents.
Which scenes are animated (to keep the cost down without hurting the start of the video):
the first POLL_ANIMATE_FIRST scenes (the hook) always, then every POLL_ANIMATE_EVERY-th scene.
The rest keep the AI picture with camera motion. When the balance is low or the service fails
twice, the video simply continues with pictures, so it is always finished and published.

Settings (all optional):
  POLL_VIDEO_MODEL      bytedance/seedance-1-pro-fast   (alibaba/wan-2.2-fast: 1 cent/s, 5 s fixed)
  POLL_VIDEO_RES        480p
  POLL_ANIMATE          1     (0 = off)
  POLL_ANIMATE_FIRST    2     (hook scenes that are always animated)
  POLL_ANIMATE_EVERY    2     (then every 2nd scene; 1 = every scene)
  POLL_MAX_CLIP_SECONDS 6
  POLL_RESERVE_USD      0.30  (balance kept for the pictures)
"""
import math
import os
import time
import urllib.parse
from pathlib import Path

import requests

GEN = "https://gen.pollinations.ai"
MEDIA = "https://media.pollinations.ai"
MOTION = ("2D cartoon animation in the same hand-drawn storybook style, characters move "
          "naturally and expressively, gentle camera motion, keep the drawing style, no text")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def key() -> str:
    return _env("POLLINATIONS_TOKEN")


def enabled() -> bool:
    return bool(key()) and _env("POLL_ANIMATE", "1").lower() not in ("0", "off", "no", "false")


def _h() -> dict:
    return {"Authorization": f"Bearer {key()}"}


def balance() -> float | None:
    try:
        r = requests.get(f"{GEN}/account/balance", headers=_h(), timeout=30)
        return float(r.json()["balance"])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None


class Animator:
    def __init__(self):
        self.on = enabled()
        self.model = _env("POLL_VIDEO_MODEL", "bytedance/seedance-1-pro-fast")
        self.res = _env("POLL_VIDEO_RES", "480p")
        self.first = int(_env("POLL_ANIMATE_FIRST", "2"))
        self.every = max(1, int(_env("POLL_ANIMATE_EVERY", "2")))
        self.max_s = int(_env("POLL_MAX_CLIP_SECONDS", "6"))
        self.reserve = float(_env("POLL_RESERVE_USD", "0.30"))
        self.per_s, self.min_s, self.fixed_s = self._model_info() if self.on else (None, 1, None)
        self.busy, self.count, self.spent = 0, 0, 0.0
        if self.on and self.per_s is None:
            print(f"   Pollinations: {self.model} not found, animation off")
            self.on = False

    def _model_info(self):
        try:
            for m in requests.get(f"{GEN}/video/models", timeout=30).json():
                if self.model in [m["name"], *m.get("aliases", [])]:
                    price = m.get("pricing", {}).get("completionVideoSeconds")
                    for v in m.get("pricing_variants", []):
                        if v.get("name") == self.res:
                            price = v.get("pricing", {}).get("completionVideoSeconds", price)
                    mn, mx = m.get("min_duration", 1), m.get("max_duration", 10)
                    return float(price), mn, (mn if mn == mx else None)
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass
        return None, 1, None

    def describe(self) -> str:
        return (f"Pollinations {self.model} {self.res} (${self.per_s:.3f}/s; hook {self.first} "
                f"scenes + every {self.every}; balance ${balance() or 0:.2f})")

    def seconds_for(self, scene_seconds: float) -> int:
        if self.fixed_s:
            return self.fixed_s
        # slow motion stretches a clip up to 1.4x, so a shorter (cheaper) clip is enough
        return max(self.min_s, min(self.max_s, math.ceil(scene_seconds / 1.4)))

    def wants(self, index: int) -> bool:
        return index < self.first or (index - self.first) % self.every == self.every - 1

    def _upload(self, picture: Path) -> str | None:
        try:
            with open(picture, "rb") as fh:
                r = requests.post(f"{MEDIA}/upload", headers=_h(), timeout=120,
                                  files={"file": (picture.name, fh, "image/jpeg")})
            if r.status_code in (200, 201, 202):
                return r.json()["url"]
            print(f"  ! Pollinations upload HTTP {r.status_code}: {r.text[:160]}")
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"  ! Pollinations upload error: {type(e).__name__}")
        return None

    def animate(self, picture: Path, action: str, scene_seconds: float, out: Path) -> bool:
        if not self.on:
            return False
        index, self.count = self.count, self.count + 1
        if not self.wants(index):
            return False
        secs = self.seconds_for(scene_seconds)
        cost = secs * self.per_s
        left = balance()
        if left is not None and left - self.reserve < cost:
            print(f"   Pollinations balance ${left:.2f}: pictures only from here (top up to animate)")
            self.on = False
            return False
        url = self._upload(picture)
        if not url:
            return self._failed()
        prompt = urllib.parse.quote(f"{action.strip().rstrip('.')}. {MOTION}"[:1500], safe="")
        params = {"model": self.model, "image": url, "duration": secs, "resolution": self.res,
                  "aspectRatio": "9:16"}
        print(f"   animating {secs}s clip ({self.model} {self.res}, ~${cost:.3f})…")
        for attempt in range(2):
            try:
                with requests.get(f"{GEN}/video/{prompt}", params=params, headers=_h(),
                                  stream=True, timeout=600) as r:
                    if r.status_code == 200 and "video" in r.headers.get("content-type", "video"):
                        with open(out, "wb") as fh:
                            for part in r.iter_content(1 << 20):
                                fh.write(part)
                        if out.stat().st_size > 10_000:
                            self.busy, self.spent = 0, self.spent + cost
                            return True
                    else:
                        print(f"  ! Pollinations video HTTP {r.status_code}: {r.text[:200]}")
                        if r.status_code in (400, 401, 402, 403):
                            if r.status_code != 400:
                                self.on = False
                            return self._failed()
            except requests.RequestException as e:
                print(f"  ! Pollinations video error: {type(e).__name__}")
            time.sleep(10)
        return self._failed()

    def _failed(self) -> bool:
        self.busy += 1
        if self.busy >= 2:
            print("   Pollinations video is not answering: pictures with camera motion for the rest")
            self.on = False
        return False
