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


# Pictures (user, 2026-12-27): FLUX 1.1 Pro, paid from the key's bonus ("Quest") balance, about
# 0.03 a picture. When it fails for a scene (timeouts and HTTP 422 in the test), the old free
# "flux" model draws that scene, so a video never gets an unrelated fallback picture.
AI_ART_MODEL = "black-forest-labs/flux.1.1-pro"
FALLBACK_MODEL = "flux"


def draw(description: str, out: Path, seed: int, w: int = 768, h: int = 1344) -> bool:
    """Draw one picture. Returns True when a real image was saved to `out`."""
    model = os.getenv("AI_ART_MODEL", "").strip() or AI_ART_MODEL
    if model != FALLBACK_MODEL and _draw(model, description, out, seed, w, h, tries=2):
        return True
    if model != FALLBACK_MODEL:
        print(f"   {model} failed for this picture: drawing it with {FALLBACK_MODEL}")
    return _draw(FALLBACK_MODEL, description, out, seed, w, h, tries=3)


def _draw(model: str, description: str, out: Path, seed: int, w: int, h: int,
          tries: int = 3) -> bool:
    prompt = f"{description.strip().rstrip('.')}. {STYLE}"[:900]
    params = {"width": w, "height": h, "seed": seed, "model": model,
              "nologo": "true", "private": "true", "safe": "true"}
    headers = {}
    token = os.getenv("POLLINATIONS_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = (KEY_URL if token else URL).format(prompt=urllib.parse.quote(prompt, safe=""))
    gap = 3 if token else 17
    for attempt in range(tries):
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
            if r.status_code in (400, 401, 403, 422):
                return False
        except requests.RequestException as e:
            print(f"  ! AI art error: {type(e).__name__}, try {attempt + 1}")
        time.sleep(gap * (attempt + 1))
    return False


def new_seed() -> int:
    return random.randint(1, 2_000_000_000)


# ---------- pictures with the series' characters in them (film episodes) ----------
CHAR_DIR = Path(__file__).resolve().parent.parent / "assets" / "characters"
_ref_urls: dict[str, str] = {}


def _ref_url(name: str) -> str | None:
    """Upload the character card once per run (white background, name tag cut off) and return
    its public URL for image models that take reference pictures."""
    if name in _ref_urls:
        return _ref_urls[name]
    card = CHAR_DIR / f"{name}.png"
    token = os.getenv("POLLINATIONS_TOKEN", "").strip()
    if not card.exists() or not token:
        return None
    from io import BytesIO
    from PIL import Image
    im = Image.open(card).convert("RGBA")
    im = im.crop((0, 0, im.width, int(im.height * 0.86)))          # drop the name tag
    bg = Image.new("RGB", im.size, "white")
    bg.paste(im, mask=im.split()[3])
    buf = BytesIO()
    bg.save(buf, "JPEG", quality=92)
    try:
        r = requests.post("https://media.pollinations.ai/upload", timeout=60,
                          headers={"Authorization": f"Bearer {token}"},
                          files={"file": (f"{name}.jpg", buf.getvalue(), "image/jpeg")})
        if r.status_code in (200, 201, 202):
            _ref_urls[name] = r.json()["url"]
            return _ref_urls[name]
        print(f"  ! reference upload HTTP {r.status_code}: {r.text[:120]}")
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"  ! reference upload error: {type(e).__name__}")
    return None


def draw_cast(description: str, cast: list[str], out: Path, seed: int,
              w: int = 768, h: int = 1344) -> bool:
    """Draw a film shot in which Buddy and/or Ollie appear, keeping their look from the
    reference cards (AI_ART_REF_MODEL, default flux.2-klein-4b: ~half a cent per picture).
    Falls back to a normal picture if references are not available."""
    from .film import CAST
    urls = [u for u in (_ref_url(c) for c in cast) if u]
    token = os.getenv("POLLINATIONS_TOKEN", "").strip()
    if not urls or not token:
        return draw(description, out, seed, w, h)
    who = "; ".join(f"{CAST[c]} (exactly as in reference picture {i + 1})"
                    for i, c in enumerate(cast) if c in CAST)
    # Buddy kept getting Ollie's glasses (3 of 13 shots on 12-29), so the no-glasses rule
    # comes first and "glasses" is no longer in the list of things to copy.
    prompt = ((("IMPORTANT: Buddy, the young man in the green hoodie, has bare eyes and wears "
                "NO glasses. ") if "buddy" in cast else "")
              + f"{description.strip().rstrip('.')}. Characters: {who}. Same 2D cartoon "
              f"character design as the references (same face, hair, beard and clothes), "
              f"placed naturally in the scene and acting. Each of these {len(urls)} hero(es) "
              f"appears only once; all other people look different from them."
              + (" Buddy, the young man in the green hoodie, wears NO glasses (only grey-bearded "
                 "Ollie wears round glasses)." if "buddy" in cast else "")
              + f" {STYLE}")[:1500]
    params = {"width": w, "height": h, "seed": seed, "nologo": "true", "private": "true",
              "safe": "true", "image": "|".join(urls),
              "model": os.getenv("AI_ART_REF_MODEL", "black-forest-labs/flux.2-klein-4b")}
    url = KEY_URL.format(prompt=urllib.parse.quote(prompt, safe=""))
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=180,
                             headers={"Authorization": f"Bearer {token}"})
            if (r.status_code == 200 and r.headers.get("content-type", "").startswith("image/")
                    and len(r.content) > 20_000):
                out.write_bytes(r.content)
                return True
            print(f"  ! cast picture HTTP {r.status_code}: {r.text[:120]!r}")
            if r.status_code in (401, 402, 403):
                break
        except requests.RequestException as e:
            print(f"  ! cast picture error: {type(e).__name__}")
        time.sleep(5 * (attempt + 1))
    return draw(description, out, seed, w, h)
