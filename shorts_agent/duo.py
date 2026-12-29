"""Ollie & Buddy episodes (since 2026-12-29): 2 quality videos a week instead of 2 a day.

Why (analysis of 2026-12-29, see README "Ollie & Buddy episodes"):
- Our channel published 51 near-identical one-narrator Shorts over still pictures in 3 weeks;
  most of the last 15 got 0 views. YouTube shows mass-produced, templated AI videos to almost
  nobody.
- A Russian channel built on the same idea as ours (a naive friend believes, a wise friend
  checks) has ~1.6M views per video: 37 polished ~2-minute episodes in 5 months, 2-3 a week,
  the SAME two recurring heroes in every frame, a real story arc (everyday thing -> "who told
  you?" -> origin story with a year and numbers -> the hidden cost -> a myth busted -> what to
  do), a fixed catchphrase ending, short titles of 2-4 words plus 3-4 hashtags.
- Our best video ever (361 views) was the old Ollie + Buddy cartoon; Buddy was taken out on
  2026-12-19.
We keep OUR heroes, our catchphrase and our own topics: nothing is copied from that channel.

Voices: Ollie = Brian (the voice of the What If agent, picked by the owner), Buddy = a younger,
brighter voice. Each line is voiced by its speaker; the heroes are drawn into every scene they
are in from the reference cards in assets/characters (aiart.draw_cast).

VIDEO_FORMAT=duo turns it on (see main.regular_script). It renders through the "film" path of
main.make_short (heroes inside the pictures, one fact plate, small captions).
"""
import json
import re

from .config import Config
from .film import CAST, CLOSING
from .writer import FALLBACK_MODELS, _chat, _client, _extract_json

VOICES = {
    # speaker -> (Edge neural voice, rate, pitch)
    "ollie": ("en-US-BrianMultilingualNeural", "+0%", "+0Hz"),   # the What If narrator voice
    "buddy": ("en-US-AndrewNeural", "+10%", "+6Hz"),            # younger, quicker, brighter
}
KOKORO = {"ollie": "bm_george", "buddy": "am_michael"}          # spare engine only

SYSTEM = """You are the head writer of "Ollie Checks", an English YouTube cartoon series about
everyday money: the tricks behind prices, labels, ads, "free" offers, cards, loans, shops, and
the history of how those tricks were invented. Two recurring heroes, always the same:
- BUDDY, a cheerful, trusting 25-year-old guy (messy brown hair, green hoodie). He believes
  packaging, ads, "everybody knows" and "it's on sale". He is lovable, never stupid: he says
  what most viewers think.
- OLLIE, a calm, witty 60-year-old retired businessman (grey beard, round glasses, tweed
  jacket). He checks everything and knows the history and the numbers behind it. Dry humour,
  never mean.
Their running line: "Buddy believes. Ollie checks."
You write a short, funny, film-like conversation for the ear: natural spoken lines, contractions,
reactions ("Wait, what?"), no lecture tone, no "did you know", no "in this video".
Facts: only well-documented events and widely accepted figures. Never invent numbers, dates,
names, studies or quotations. If unsure, leave the detail out or say "about" / "reportedly".
Never attack a real brand by name in a negative way: talk about the product type or the
industry practice ("instant noodle makers", "most gyms"); a famous historical company may be
named when it is the documented origin of a practice. General education only: no personal
financial, investment, tax or legal advice, no stock or coin tips, no get-rich-quick.
You answer with JSON only."""

PROMPT = """{topic_line}
Do NOT repeat any of these earlier topics (also not with other words):
{history}

Write ONE episode, 95-130 seconds when spoken (230-310 words), as a conversation between Buddy
and Ollie. The structure (follow it, but word everything freshly for this topic):
1. HOOK (scenes 1-2): Buddy is in the middle of an everyday money moment and happy about it
   (paying for something, signing up, grabbing a deal, believing a label). First line max 12
   words, it must make the viewer think "I do that too".
2. Ollie stops him with one sharp, calm question ("Buddy, who told you that's a deal?").
   Buddy gives the naive reason everyone gives.
3. "Look." Ollie takes him (and the viewer) back to where the trick was born: a real place and
   year, the person or company that started it and why (3-6 lines, the most vivid part).
4. How it works on us today, with 2-3 concrete, well-documented numbers. Buddy reacts ("Wait,
   so I paid...?").
5. Buddy asks about a popular myth around the topic ("Is it true that...?"). Ollie answers
   honestly: busts it, or says what part is true. This keeps the episode fair.
6. The practical rule: one thing the viewer can do today, in Ollie's words, and a short funny
   last exchange between them.
Do NOT write a sign-off: the closing line "{closing}" is added automatically.

Rules:
- 24-36 scenes. Every scene is ONE spoken line (max 22 words) by "buddy" or "ollie". No
  narrator. In part 3 Ollie tells the story while the pictures show the past.
- Every scene has "image": a film shot for an illustrator, 15-35 English words: camera shot
  (close-up / medium / wide / over-the-shoulder), place, who is in the frame, what they do,
  their emotion, light. For the past (part 3), describe the era, place and people of that time
  and the year's look (clothes, cars, shops). Never text, signs with words, logos or brand names
  in the picture.
- Every scene has "cast": which heroes are VISIBLE: [], ["buddy"], ["ollie"] or
  ["buddy", "ollie"]. Present-day scenes show the heroes (often both, reacting to each other);
  past scenes usually show only people of that time ([]).
- Every scene has "motion": what moves in the shot, 5-15 words.
- One or two scenes (the key number, the busted myth) have "plate": {{"big": "max 22
  characters", "small": "max 40 characters"}}, for example {{"big": "1958, OSAKA", "small":
  "The first instant noodles"}}. All other scenes have "plate": null.
- "title": the name of the trick in 2-5 words, like the title of a fable, intriguing, true,
  no question, no emoji, no hashtags, max 40 characters ("The Free Trial Trap",
  "The 99-Cent Illusion").
- "hashtags": 3-4 lowercase hashtags from: #money #psychology #marketing #criticalthinking
  #finance #shopping #history #business #personalfinance.
- "description": 1-2 plain sentences that say what the viewer learns (no hashtags).

Return ONLY JSON:
{{"topic": "...", "title": "...", "hashtags": ["#money", "..."], "description": "...",
  "scenes": [{{"speaker": "buddy", "text": "...", "image": "...", "cast": ["buddy"],
               "motion": "...", "plate": null}}, ...]}}"""

FACTCHECK = """You are a careful fact-checker for an educational money cartoon. Check every
factual claim (history, years, places, names, numbers, studies, how a practice works) as of
December 2026. If a claim is doubtful, legendary or too precise to be sure, rewrite it into a
statement that is surely true ("in the 1950s" instead of an exact day, "about" for a figure),
mark a famous but unproven detail with "reportedly", or remove it. Fix the plates and the
description the same way. Keep the conversation, the jokes, the JSON shape, 24-36 scenes and
1-2 plates.

Episode:
{script}

Return ONLY the corrected JSON."""

EDITOR = """You are the editor of a cartoon series whose episodes get millions of views. Make
this episode better so viewers watch to the end: the first line grabs in under 3 seconds, every
line sounds spoken and natural, Buddy is lovable and funny, Ollie is calm and sharp, the
story part is vivid with a place, a year and a person, something new happens every 5-10
seconds, the myth answer is fair, the last exchange is funny. Cut filler and lecture tone.
Keep the facts as they are (do not add new ones), 24-36 scenes, 230-310 words, the same JSON
shape and topic, 1-2 plates. Do not add a sign-off.

Episode:
{script}

Return ONLY the improved JSON."""

TOPICS = """Examples of the KIND of topic (never reuse these exact ones blindly, pick fresh):
"free" trials that auto-renew, the 99-cent price ending, minimum payments on a credit card,
extended warranties, "buy now, pay later", loyalty points, shrinkflation, the decoy medium
size, supermarket layout, "limited time" countdowns, gift cards that are never spent, bank
overdraft fees, gym memberships, lottery odds, coupons, "sale" prices crossed out, tipping
screens, subscription boxes, the history of the credit card, the invention of the shopping
cart, why casinos have no clocks, why stores play slow music, bottled water, diamond rings."""


def _problems(s: dict) -> list[str]:
    issues = []
    scenes = s.get("scenes") or []
    if not 22 <= len(scenes) <= 38:
        issues.append(f"Use 24-36 scenes (you used {len(scenes)}).")
    words = sum(len(str(x.get("text", "")).split()) for x in scenes)
    if not 215 <= words <= 330:
        issues.append(f"Use 230-310 words in total (you wrote {words}).")
    for x in scenes:
        if x.get("speaker") not in VOICES or not str(x.get("text", "")).strip() \
                or not str(x.get("image", "")).strip():
            issues.append('Every scene needs "speaker" ("buddy" or "ollie"), "text" and "image".')
            break
        if not isinstance(x.get("cast", []), list) or any(c not in CAST for c in x.get("cast") or []):
            issues.append('"cast" must be a list with only "buddy" and/or "ollie".')
            break
    if scenes and scenes[0].get("speaker") != "buddy":
        issues.append("Buddy speaks first: open with his everyday money moment.")
    if scenes and len(str(scenes[0].get("text", "")).split()) > 13:
        issues.append("The first line must be at most 12 words.")
    plates = [x for x in scenes if isinstance(x.get("plate"), dict) and x["plate"].get("big")]
    if not 1 <= len(plates) <= 2:
        issues.append(f'One or two scenes must have a "plate" (found {len(plates)}).')
    title = str(s.get("title") or "").strip()
    if not title or len(title) > 45 or "?" in title or "#" in title:
        issues.append("Title: the trick's name in 2-5 words, max 40 characters, no ? or #.")
    if sum(1 for x in scenes if x.get("cast")) < len(scenes) // 3:
        issues.append("Show the heroes in at least a third of the scenes (cast).")
    return issues


def _query(text: str) -> str:
    return " ".join(re.findall(r"[a-zA-Z]+", text)[:3]) or "city street"


HASHTAGS = ["#money", "#psychology", "#marketing", "#criticalthinking", "#finance", "#shopping",
            "#history", "#business", "#personalfinance"]


def _to_script(s: dict) -> dict:
    scenes = []
    for x in s["scenes"]:
        who = x["speaker"]
        sc = {"speaker": who, "edge": VOICES[who][0], "rate": VOICES[who][1],
              "pitch": VOICES[who][2], "voice": KOKORO[who], "text": str(x["text"]).strip(),
              "image": str(x["image"]).strip(),
              "cast": [c for c in (x.get("cast") or []) if c in CAST],
              "motion": str(x.get("motion") or "").strip(), "query": _query(str(x["image"]))}
        p = x.get("plate")
        if isinstance(p, dict) and p.get("big"):
            sc["plate"] = {"big": str(p["big"]).strip()[:26],
                           "small": str(p.get("small") or "").strip()[:48]}
        scenes.append(sc)
    scenes.append({"speaker": "ollie", "edge": VOICES["ollie"][0], "rate": VOICES["ollie"][1],
                   "pitch": VOICES["ollie"][2], "voice": KOKORO["ollie"], "text": CLOSING,
                   "cast": ["ollie", "buddy"],
                   "image": "medium shot on a cozy city street at sunset: Ollie, the grey-bearded "
                            "mentor with round glasses, winks at the camera and raises a magnifying "
                            "glass; Buddy in his green hoodie grins and gives a thumbs-up beside him",
                   "motion": "Ollie winks and lifts his magnifying glass, Buddy gives a thumbs-up",
                   "query": "old man winking"})
    tags = [t.lower() if t.startswith("#") else "#" + t.lower()
            for t in (s.get("hashtags") or []) if isinstance(t, str)]
    tags = [t for t in tags if t in HASHTAGS][:4] or ["#money", "#psychology", "#marketing"]
    name = str(s["title"]).strip().rstrip(".")
    title = f"{name}. {' '.join(tags)}"[:100]
    desc = (str(s.get("description") or "").strip() + "\n\nBuddy believes. Ollie checks.\n"
            + " ".join(tags)).strip()
    return {"topic": s["topic"], "title": title, "name": name, "description": desc,
            "tags": [t.lstrip("#") for t in tags] + ["ollie checks", "money tricks"],
            "scenes": scenes, "format": "film", "kind": "duo"}


def _ask(client, models, prompt: str) -> dict:
    raw = _chat(client, models, [{"role": "system", "content": SYSTEM},
                                 {"role": "user", "content": prompt}])
    return _extract_json(re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL))


def write_duo(cfg: Config, past_topics: list[str], forced_topic: str | None = None,
              past_titles: list[str] | None = None) -> dict:
    from .formats import too_similar
    client, model = _client(cfg)
    models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
    history = "\n".join(f"- {t}" for t in past_topics[-90:]) or "- (none yet)"
    topic_line = (f"The topic of this episode is: {forced_topic}" if forced_topic
                  else "Choose the topic yourself: one everyday money trick or habit that "
                       "millions of people meet every week and that has a real origin story.\n"
                       + TOPICS)
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": PROMPT.format(topic_line=topic_line, history=history,
                                                          closing=CLOSING)}]
    for attempt in range(4):
        raw = re.sub(r"<think>.*?</think>", "", _chat(client, models, messages), flags=re.DOTALL)
        try:
            s = _extract_json(raw)
            issues = _problems(s)
            old = None if forced_topic else too_similar(
                f"{s.get('topic', '')} {s.get('title', '')}", (past_titles or []) + past_topics)
            if old:
                issues.append(f'Too close to an earlier video ("{old}"): pick another topic.')
        except (ValueError, json.JSONDecodeError) as e:
            s, issues = None, [f"Invalid JSON: {e}"]
        if not issues:
            for name, step in (("editor pass", EDITOR), ("fact check", FACTCHECK)):
                try:
                    better = _ask(client, models, step.format(script=json.dumps(s, ensure_ascii=False)))
                    if not _problems(better):
                        s = better
                        print(f"   {name}: ok")
                    else:
                        print(f"   {name}: result broke the rules, kept the previous version")
                except Exception as e:
                    print(f"   {name} skipped: {type(e).__name__}")
            return _to_script(s)
        print(f"  ↻ episode revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: "
                                                 + " ".join(issues)}]
    raise RuntimeError("Could not get a valid Ollie & Buddy episode after 4 attempts")
