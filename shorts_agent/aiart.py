"""Free AI illustrations for every scene (Pollinations.ai, no key needed).

One fixed art style for the whole channel, so every scene looks drawn by the same artist.
If the service is slow or down, the caller falls back to Pixabay illustrations.
Set AI_ART=0 to switch it off. POLLINATIONS_TOKEN (optional) raises the free rate limit.
"""
import os
import random
import time
import urllib.parse
from pathlib import Path

import requests

STYLE = ("warm hand-drawn 2D cartoon illustration, storybook comic style, clean bold outlines, "
         "soft cinematic lighting, rich warm colours, detailed background, expressive faces, "
         "vertical composition, no text, no letters, no logos, no watermark")
URL = "https://image.pollinations.ai/prompt/{prompt}"        # anonymous: ~1 picture / 15 s
KEY_URL = "https://gen.pollinations.ai/image/{prompt}"       # with a free key from enter.pollinations.ai
_last_call = [0.0]


def enabled() -> bool:
    # Without a free key the anonymous tier answers ~1 request in 3 (HTTP 402): too slow and
    # the video would mix drawn and stock pictures. So AI art runs only with POLLINATIONS_TOKEN.
    flag = os.getenv("AI_ART", "auto").strip().lower()
    if flag in ("0", "false", "no", "off"):
        return False
    return bool(os.getenv("POLLINATIONS_TOKEN", "").strip()) or flag in ("1", "true", "yes", "on")


def draw(description: str, out: Path, seed: int, w: int = 768, h: int = 1344) -> bool:
    """Draw one picture. Returns True when a real image was saved to `out`."""
    prompt = f"{description.strip().rstrip('.')}. {STYLE}"[:900]
    params = {"width": w, "height": h, "seed": seed, "model": os.getenv("AI_ART_MODEL", "flux"),
              "nologo": "true", "private": "true", "safe": "true"}
    headers = {}
    token = os.getenv("POLLINATIONS_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = (KEY_URL if token else URL).format(prompt=urllib.parse.quote(prompt, safe=""))
    gap = 3 if token else 17
    for attempt in range(3):
        wait = gap - (time.time() - _last_call[0])  # be gentle with the free tier
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
        try:
            r = requests.get(url, params=params, headers=headers, timeout=120)
            ok = (r.status_code == 200 and r.headers.get("content-type", "").startswith("image/")
                  and len(r.content) > 20_000)
            if ok:
                out.write_bytes(r.content)
                return True
            print(f"  ! AI art HTTP {r.status_code} ({len(r.content)} bytes), try {attempt + 1}")
            if r.status_code in (400, 401, 403):
                return False
        except requests.RequestException as e:
            print(f"  ! AI art error: {type(e).__name__}, try {attempt + 1}")
        time.sleep(gap * (attempt + 1))
    return False


def new_seed() -> int:
    return random.randint(1, 2_000_000_000)
