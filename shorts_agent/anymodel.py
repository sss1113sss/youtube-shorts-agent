"""AnyModel (anymodel.org): one key for the script LLM, scene pictures and animated clips.

Set ANYMODEL_API_KEY (GitHub secret). Then every scene is:
  1. drawn by an image model in the channel's cartoon style (am/flux.2-klein-4b is free),
  2. brought to life by a video model (image-to-video, xai/grok-imagine-video by default).
If the video service is busy or the balance runs low, the scene keeps its AI picture with the
usual camera motion, so a video is always finished and published.

Settings (all optional):
  ANYMODEL_IMAGE_MODEL      am/flux.2-klein-4b
  ANYMODEL_VIDEO_MODEL      xai/grok-imagine-video
  ANYMODEL_VIDEO_RES        480p                 (480p is the cheapest tier)
  ANYMODEL_ANIMATE          1                    (0 = pictures only, no paid video)
  ANYMODEL_MAX_CLIP_SECONDS 8                    (a clip is slowed / looped to fill a longer scene)
  ANYMODEL_RESERVE          0                    (balance tokens never spent on video)
"""
import base64
import math
import os
import time
import uuid
from pathlib import Path

import requests

BASE = os.getenv("ANYMODEL_BASE_URL", "https://anymodel.org/v1").rstrip("/")
STYLE = ("warm hand-drawn 2D cartoon illustration, storybook comic style, clean bold outlines, "
         "soft cinematic lighting, rich warm colours, detailed background, expressive faces, "
         "vertical composition, no text, no letters, no logos, no watermark")
MOTION = ("2D cartoon animation in the same hand-drawn storybook style, characters move "
          "naturally and expressively, gentle camera motion, keep the drawing style, no text")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def key() -> str:
    k = _env("ANYMODEL_API_KEY")
    if not k and _env("LLM_PROVIDER").lower() == "anymodel":
        k = _env("LLM_API_KEY")
    return k


def enabled() -> bool:
    return bool(key())


def _h() -> dict:
    return {"Authorization": f"Bearer {key()}"}


def balance() -> int | None:
    try:
        r = requests.get(f"{BASE}/balance", headers=_h(), timeout=30)
        r.raise_for_status()
        return int(r.json().get("balance", 0))
    except (requests.RequestException, ValueError):
        return None


# ---------- pictures ----------
def draw(description: str, out: Path, w: int = 768, h: int = 1344) -> bool:
    model = _env("ANYMODEL_IMAGE_MODEL", "am/flux.2-klein-4b")
    prompt = f"{description.strip().rstrip('.')}. {STYLE}"[:800]
    body = {"model": model, "prompt": prompt, "n": 1, "size": f"{w}x{h}",
            "response_format": "b64_json"}
    for attempt in range(3):
        try:
            r = requests.post(f"{BASE}/images/generations", headers=_h(), json=body, timeout=180)
            if r.status_code == 200:
                data = r.json()["data"][0]
                if data.get("b64_json"):
                    out.write_bytes(base64.b64decode(data["b64_json"]))
                elif data.get("url"):
                    out.write_bytes(requests.get(data["url"], timeout=120).content)
                if out.exists() and out.stat().st_size > 20_000:
                    return True
            print(f"  ! AnyModel image HTTP {r.status_code}: {r.text[:160]}")
            if r.status_code in (400, 401, 402, 403):
                return False
        except (requests.RequestException, KeyError, IndexError, ValueError) as e:
            print(f"  ! AnyModel image error: {type(e).__name__}")
        time.sleep(5 * (attempt + 1))
    return False


# ---------- animated clips ----------
class Animator:
    """Turns scene pictures into short animated clips, within the key's balance."""

    def __init__(self):
        self.on = enabled() and _env("ANYMODEL_ANIMATE", "1").lower() not in ("0", "off", "no",
                                                                               "false")
        self.model = _env("ANYMODEL_VIDEO_MODEL", "xai/grok-imagine-video")
        self.res = _env("ANYMODEL_VIDEO_RES", "480p")
        self.max_s = int(_env("ANYMODEL_MAX_CLIP_SECONDS", "8"))
        self.reserve = int(_env("ANYMODEL_RESERVE", "0"))
        self.rate = self._rate() if self.on else None
        self.busy = 0
        if self.on and not self.rate:
            print("   AnyModel: video model price unknown, animation off for this run")
            self.on = False

    def _rate(self) -> int | None:
        try:
            r = requests.get(f"{BASE}/models/video", headers=_h(), timeout=30)
            for m in r.json().get("data", []):
                if m["id"] == self.model:
                    b = m.get("billing", {})
                    rates = b.get("rates", {})
                    rate = rates.get(self.res) or rates.get("default")
                    if rate is None and rates:
                        self.res, rate = next(iter(rates.items()))
                    return int(rate * b.get("coefficient", {}).get("output", 1))
        except (requests.RequestException, ValueError, KeyError):
            pass
        return None

    def describe(self) -> str:
        return f"AnyModel {self.model} {self.res} (balance {balance() or 0:,} tokens)"

    def seconds_for(self, scene_seconds: float) -> int:
        # slow-motion stretches a clip up to 1.4x, so a shorter (cheaper) clip is enough
        return max(1, min(self.max_s, math.ceil(scene_seconds / 1.4)))

    def animate(self, picture: Path, action: str, scene_seconds: float, out: Path) -> bool:
        if not self.on:
            return False
        secs = self.seconds_for(scene_seconds)
        cost = secs * self.rate
        left = balance()
        if left is not None and left - self.reserve < cost:
            print(f"   AnyModel balance {left:,} < {cost:,} for a {secs}s clip: "
                  "pictures only from here (top up the key to animate)")
            self.on = False
            return False
        img = "data:image/jpeg;base64," + base64.b64encode(picture.read_bytes()).decode()
        body = {"model": self.model, "prompt": f"{action.strip().rstrip('.')}. {MOTION}"[:3500],
                "image": {"url": img}, "duration": secs, "resolution": self.res,
                "aspect_ratio": "9:16"}
        try:
            r = requests.post(f"{BASE}/videos/generations", json=body, timeout=120,
                              headers={**_h(), "Idempotency-Key": str(uuid.uuid4())})
        except requests.RequestException as e:
            print(f"  ! AnyModel video error: {type(e).__name__}")
            return self._failed()
        if r.status_code not in (200, 201, 202):
            print(f"  ! AnyModel video HTTP {r.status_code}: {r.text[:200]}")
            if r.status_code in (401, 402, 403):
                self.on = False
            return self._failed()
        job = r.json()
        rid = job.get("request_id") or job.get("id")
        ticket = r.headers.get("x-9router-connection-id")
        if not rid:
            print(f"  ! AnyModel video: no request id in {str(job)[:200]}")
            return self._failed()
        print(f"   animating {secs}s clip ({self.model} {self.res}, ~{cost:,} tokens)…")
        return self._wait(rid, ticket, out)

    def _wait(self, rid: str, ticket: str | None, out: Path, limit: int = 900) -> bool:
        hdr = {**_h(), **({"x-9router-connection-id": ticket} if ticket else {})}
        t0 = time.time()
        while time.time() - t0 < limit:
            time.sleep(8)
            try:
                p = requests.get(f"{BASE}/videos/{rid}", headers=hdr, timeout=60)
                job = p.json() if p.content else {}
            except (requests.RequestException, ValueError):
                continue
            status = str(job.get("status") or job.get("state") or "").lower()
            if status in ("failed", "error", "expired", "cancelled", "canceled", "rejected"):
                print(f"  ! AnyModel video job {status}: {str(job)[:200]}")
                return self._failed()
            has_url = bool(job.get("video") or job.get("url") or job.get("video_url")
                           or job.get("result"))
            if status in ("done", "completed", "succeeded", "success", "complete") or has_url:
                try:
                    with requests.get(f"{BASE}/videos/{rid}/content", headers=hdr, stream=True,
                                      timeout=300) as dl:
                        dl.raise_for_status()
                        with open(out, "wb") as fh:
                            for part in dl.iter_content(1 << 20):
                                fh.write(part)
                    if out.stat().st_size > 10_000:
                        self.busy = 0
                        return True
                except requests.RequestException as e:
                    print(f"  ! AnyModel video download error: {type(e).__name__}")
                return self._failed()
        print("  ! AnyModel video: timed out")
        return self._failed()

    def _failed(self) -> bool:
        self.busy += 1
        if self.busy >= 2:
            print("   AnyModel video is not answering: AI pictures with camera motion for the "
                  "rest of this video")
            self.on = False
        return False
