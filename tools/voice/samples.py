"""Make short voice samples with several free Edge neural voices (to pick the narrator)."""
import asyncio
from pathlib import Path

import edge_tts

TEXT = ("Facebook paid $19 billion for an engineer they rejected. In 2009, programmer Brian "
        "Acton applied at Twitter, and failed. Months later, Facebook turned him down too. "
        "So he built WhatsApp. Five years later, Facebook bought it, from him.")
VOICES = [("1-current-christopher", "en-US-ChristopherNeural", "+8%"),
          ("2-brian", "en-US-BrianMultilingualNeural", "+5%"),
          ("3-andrew", "en-US-AndrewMultilingualNeural", "+5%"),
          ("4-davis", "en-US-DavisNeural", "+5%"),
          ("5-guy", "en-US-GuyNeural", "+5%")]
OUT = Path("samples")


async def main():
    OUT.mkdir(exist_ok=True)
    for name, voice, rate in VOICES:
        try:
            await edge_tts.Communicate(TEXT, voice, rate=rate).save(str(OUT / f"{name}.mp3"))
            print("ok", name)
        except Exception as e:
            print("FAILED", name, type(e).__name__, e)

asyncio.run(main())
