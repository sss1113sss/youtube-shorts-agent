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

Owner's sample (2026-12-29): our own Short about Ford's $5 day (X9wn-LI7r0o, 56 s), where
Ollie and Buddy stand inside the 1914 scene: "make videos like this one, only fix the voice and
where the text sits". So: 55-75 s, the heroes in almost every shot, also in the past, Brian's
voice for Ollie, and small captions low on the screen instead of over the middle of the frame.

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

Write ONE episode, 55-75 seconds when spoken (150-200 words), as a conversation between Buddy
and Ollie. The structure (follow it, but word everything freshly for this topic):
1. HOOK (scenes 1-2): Buddy is in the middle of an everyday money moment and happy about it
   (paying for something, signing up, grabbing a deal, believing a label). First line max 12
   words, it must make the viewer think "I do that too".
2. Ollie stops him with one sharp, calm question ("Buddy, who told you that's a deal?").
   Buddy gives the naive reason everyone gives.
3. "Look." Ollie takes him (and the viewer) back to where the trick was born: a real place and
   year, the person or company that started it and why (3-5 lines, the most vivid part). Both
   heroes STAND INSIDE that past scene like time travellers, among the people of that year:
   Ollie explains, Buddy looks around amazed (still in his hoodie, phone in hand).
4. How it works on us today, with 2-3 concrete, well-documented numbers. Buddy reacts ("Wait,
   so I paid...?").
5. Buddy asks about a popular myth around the topic ("Is it true that...?"). Ollie answers
   honestly: busts it, or says what part is true. This keeps the episode fair.
6. The practical rule: one thing the viewer can do today, in Ollie's words, and a short funny
   last exchange between them.
Do NOT write a sign-off and never use the words "Buddy believes" or "Ollie checks" in a line:
the closing line "{closing}" is added automatically right after your last line.
Everything Buddy says must be something a real person really says or does (no impossible
numbers like "my payment covered one penny"); every claim must be true as stated.

Rules:
- 16-24 scenes. Every scene is ONE spoken line (max 18 words) by "buddy" or "ollie". No
  narrator. In part 3 Ollie tells the story while both heroes stand in the past.
- Every scene has "image": a film shot for an illustrator, 15-35 English words: camera shot
  (close-up / medium / wide / over-the-shoulder), place, who is in the frame, what they do,
  their emotion, light. For the past (part 3), describe the era, place and people of that time
  and the year's look (clothes, cars, shops). Never text, signs with words, logos or brand names
  in the picture, and never charts, graphs, papers, menus or screens with writing (they come
  out as garbled letters): show people, places and objects instead.
- Every scene has "cast": which heroes are VISIBLE: [], ["buddy"], ["ollie"] or
  ["buddy", "ollie"]. Almost every scene shows the heroes (often both, reacting to each
  other), also the past scenes, where they stand among the people of that time; at most 2
  scenes without them.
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
December 2026. Keep the vivid origin story (place, year, person) when it is documented:
correct its details rather than blur them. If a claim is doubtful, legendary or too precise to be sure, rewrite it into a
statement that is surely true ("in the 1950s" instead of an exact day, "about" for a figure),
mark a famous but unproven detail with "reportedly", or remove it. Fix the plates and the
description the same way. Keep the conversation, the jokes, the JSON shape, 16-24 scenes and
1-2 plates.

Episode:
{script}

Return ONLY the corrected JSON."""

EDITOR = """You are the editor of a cartoon series whose episodes get millions of views. Make
this episode better so viewers watch to the end: the first line grabs in under 3 seconds, every
line sounds spoken and natural, Buddy is lovable and funny, Ollie is calm and sharp, the
story part is vivid with a place, a year and a person, something new happens every 5-10
seconds, the myth answer is fair, the last exchange is funny. Every line must fit its speaker:
Buddy asks, reacts, jokes and believes; Ollie knows and explains; Buddy never explains the
trick. The story must make sense from start to end. Cut filler and lecture tone.
Keep the facts as they are (do not add new ones), 16-24 scenes, 150-200 words, the same JSON
shape and topic, 1-2 plates. Do not add a sign-off.

Episode:
{script}

Return ONLY the improved JSON."""

# Topics with a well-documented origin, so the story part is vivid AND true. In the first test
# (2026-12-29, "the decoy size") the fact check had to blur the origin into "researchers have
# long tested", and the episode lost its best part. The agent takes the first seed whose topic
# is not in the history yet; after the list it picks topics itself.
SEEDS = [
    ("Credit cards nobody asked for and the minimum payment",
     "In September 1958 Bank of America mailed about 60,000 unsolicited BankAmericard credit "
     "cards to people in Fresno, California (the 'Fresno drop'), the start of mass-market "
     "credit cards. Since the US CARD Act of 2009, statements must show how long it takes to "
     "pay off the balance with minimum payments only."),
    ("Why you walk the whole supermarket",
     "Clarence Saunders opened the first Piggly Wiggly in Memphis, Tennessee in 1916, the first "
     "widely known self-service grocery: shoppers took a basket and walked a set path past all "
     "the shelves instead of asking a clerk. Walking past goods leads to unplanned purchases."),
    ("Loyalty points and the stamps grandma collected",
     "Sperry & Hutchinson started S&H Green Stamps in 1896: shops gave stamps with purchases, "
     "people pasted them into books and swapped them for goods. American Airlines launched the "
     "AAdvantage frequent flyer program in 1981. Points keep you coming back to one seller."),
    ("Why light bulbs and gadgets stop working",
     "In 1924 major lamp makers formed the Phoebus cartel, which agreed to limit the life of "
     "incandescent bulbs to about 1,000 hours and fined members whose bulbs lasted longer. It is "
     "the classic documented example of planned obsolescence."),
    ("Free trials that bill you if you forget",
     "Mail-order record clubs from 1955 on (the Columbia Record Club) offered a stack of records "
     "for almost nothing, then sent a new record every month and billed you unless you "
     "returned a card saying no: the 'negative option'. Auto-renewing free trials work the same "
     "way."),
    ("Why stores play slow music",
     "In a 1982 study in the Journal of Marketing, Ronald Milliman found that supermarket "
     "shoppers moved more slowly with slow-tempo background music and daily sales were about "
     "38 percent higher than with fast music."),
    ("The coupon that made a drink famous",
     "From 1887 Asa Candler's Coca-Cola company handed out coupons for a free glass of "
     "Coca-Cola; the company says that by 1913 about one in nine Americans had got a free one. "
     "Coupons make you try something, then pay for it next time."),
    ("Why there is a price tag at all",
     "In the 1800s most shops haggled. Quaker merchants were known for one fixed price for "
     "everyone, and John Wanamaker's Philadelphia store, opened in the 1870s, made price tags "
     "and money-back guarantees popular."),
    ("Why malls make you forget what you came for",
     "Victor Gruen designed Southdale Center in Edina, Minnesota, the first fully enclosed "
     "shopping mall in the US, opened in 1956. The 'Gruen transfer' is the name for the moment "
     "a shopper gets distracted by the layout and starts buying on impulse; Gruen himself later "
     "criticised what malls became."),
    ("The real story of Black Friday",
     "In the 1950s and 1960s Philadelphia police called the day after Thanksgiving 'Black "
     "Friday' because of the crowds and traffic. Retailers later retold it as the day stores "
     "go 'into the black'. Doorbuster deals are built to get you through the door."),
    ("The free gift with purchase",
     "Estee Lauder is credited with popularising the 'gift with purchase' for cosmetics in the "
     "1940s and 1950s: a free sample makes a shopper buy the full product and come back."),
    ("Paying for bottled water",
     "In 1977 Perrier launched a big US advertising campaign with TV ads narrated by Orson "
     "Welles, and bottled water became a status drink in America. In most of the US tap water "
     "is safe and costs a tiny fraction of a cent per glass."),
    ("The home party where you feel you must buy",
     "In the early 1950s Brownie Wise built Tupperware's home party sales: a friend hosts, guests "
     "see the products, and buying feels like being polite to the host. Party plans use social "
     "pressure and the wish to return a favour."),
    ("The dinner that started the credit card",
     "Diners Club was founded in 1950 by Frank McNamara and Ralph Schneider in New York, the "
     "first multi-purpose charge card. The famous story that McNamara forgot his wallet at a "
     "dinner is widely told but was reportedly a publicity story (good for the myth part)."),
    ("Why the milk is at the back of the store",
     "A popular belief says stores put milk at the back so you walk past everything else. "
     "Grocery experts say the location also comes from logistics: the cold storage and "
     "delivery doors are at the back. Either way, the walk past other goods leads to extra "
     "buys."),
]

TOPICS = """Examples of the KIND of topic (never reuse these exact ones blindly, pick fresh):
"free" trials that auto-renew, the 99-cent price ending, minimum payments on a credit card,
extended warranties, "buy now, pay later", loyalty points, shrinkflation, the decoy medium
size, supermarket layout, "limited time" countdowns, gift cards that are never spent, bank
overdraft fees, gym memberships, lottery odds, coupons, "sale" prices crossed out, tipping
screens, subscription boxes, the history of the credit card, the invention of the shopping
cart, why casinos have no clocks, why stores play slow music, bottled water, diamond rings."""


def _problems(s: dict, year: str | None = None) -> list[str]:
    issues = []
    scenes = s.get("scenes") or []
    if not 15 <= len(scenes) <= 26:
        issues.append(f"Use 16-24 scenes (you used {len(scenes)}).")
    words = sum(len(str(x.get("text", "")).split()) for x in scenes)
    if not 140 <= words <= 215:
        issues.append(f"Use 150-200 words in total (you wrote {words}).")
    for x in scenes:
        if x.get("speaker") not in VOICES or not str(x.get("text", "")).strip() \
                or not str(x.get("image", "")).strip():
            issues.append('Every scene needs "speaker" ("buddy" or "ollie"), "text" and "image".')
            break
        if not isinstance(x.get("cast", []), list) or any(c not in CAST for c in x.get("cast") or []):
            issues.append('"cast" must be a list with only "buddy" and/or "ollie".')
            break
    if any(re.search(r"buddy believes|ollie checks", str(x.get("text", "")), re.I) for x in scenes):
        issues.append('Do not use the catchphrase "Buddy believes. Ollie checks." in any line: '
                      'it is added automatically at the end.')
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
    # The 12-29 preview dropped "September 1958 in Fresno" and the past lost its point.
    if year and not any(year in str(x.get("text", "")) for x in scenes):
        issues.append(f"Ollie must say the year {year} and the place of the origin story out "
                      f"loud when the heroes step into the past.")
    if year and not any(year in str((x.get("plate") or {}).get("big", "")) for x in plates):
        issues.append(f'The plate of the first past scene must show the year {year} '
                      f'and the place (e.g. "big": "SEPTEMBER {year}").')
    if sum(1 for x in scenes if not x.get("cast")) > 3:
        issues.append("Show the heroes in almost every scene, also in the past (cast).")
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
              # Buddy alone came out with Ollie's glasses in 4 of 4 test shots; with both heroes
              # in the frame he looks right, so a Buddy shot always shows Ollie too
              "cast": (["buddy", "ollie"] if [c for c in (x.get("cast") or []) if c in CAST] == ["buddy"]
                       else [c for c in (x.get("cast") or []) if c in CAST]),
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


# Winter season (January 2027, see season.json): every episode is about a winter money moment.
WINTER_TOPIC = """Choose the topic yourself: one everyday money trick, habit or myth that belongs to
WINTER and that millions of people meet in January, with a real, documented origin story.
The whole episode happens in winter: snow outside, warm coats, scarves, hot drinks, short days.
Examples of the KIND of topic (pick a fresh one, check the list of earlier topics):
- January sales and "white sales" (the first one is credited to a Philadelphia store in the 1870s)
- heating bills and thermostat myths (does turning the heat off and on cost more?)
- space heaters versus central heating, what a warm room really costs
- "Blue Monday", a January date invented for a travel advertising campaign
- gift cards nobody spends after the holidays, and who keeps the money
- holiday returns and restocking fees in January
- ski passes and season passes, how resorts sell winter in advance
- winter tyres and snow-day "storm surge" prices for bread, milk and shovels
- hot chocolate, coffee and the price of a warm drink in the cold
- the first credit card bill after the holidays
Never a New Year resolution or gym topic (already done)."""


def write_duo(cfg: Config, past_topics: list[str], forced_topic: str | None = None,
              past_titles: list[str] | None = None) -> dict:
    from .formats import too_similar
    client, model = _client(cfg)
    models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
    history = "\n".join(f"- {t}" for t in past_topics[-90:]) or "- (none yet)"
    done = {t.strip().lower() for t in past_topics}
    from . import winter_fx
    winter = winter_fx.active() and not forced_topic
    seed = None if forced_topic or winter else next((sd for sd in SEEDS if sd[0].lower() not in done), None)
    year = (re.findall(r"\b1[6-9]\d\d\b", seed[1]) or [None])[0] if seed else None
    if forced_topic:
        topic_line = f"The topic of this episode is: {forced_topic}"
    elif seed:
        topic_line = (f"The topic of this episode is: {seed[0]}\nDocumented facts to build the "
                      f"story on (use them; add no numbers beyond them unless you are certain): "
                      f"{seed[1]}")
        print(f"   topic seed: {seed[0]}")
    elif winter:
        topic_line = WINTER_TOPIC
        print("   ❄ winter season: a winter topic")
    else:
        topic_line = ("Choose the topic yourself: one everyday money trick or habit that "
                      "millions of people meet every week and that has a real origin story.\n"
                      + TOPICS)
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": PROMPT.format(topic_line=topic_line, history=history,
                                                          closing=CLOSING)}]
    for attempt in range(4):
        raw = re.sub(r"<think>.*?</think>", "", _chat(client, models, messages), flags=re.DOTALL)
        try:
            s = _extract_json(raw)
            issues = _problems(s, year)
            old = None if forced_topic or seed else too_similar(
                f"{s.get('topic', '')} {s.get('title', '')}", (past_titles or []) + past_topics)
            if old:
                issues.append(f'Too close to an earlier video ("{old}"): pick another topic.')
        except (ValueError, json.JSONDecodeError) as e:
            s, issues = None, [f"Invalid JSON: {e}"]
        if not issues:
            for name, step in (("editor pass", EDITOR), ("fact check", FACTCHECK)):
                try:
                    better = _ask(client, models, step.format(script=json.dumps(s, ensure_ascii=False)))
                    if not _problems(better, year):
                        s = better
                        print(f"   {name}: ok")
                    else:
                        print(f"   {name}: result broke the rules, kept the previous version")
                except Exception as e:
                    print(f"   {name} skipped: {type(e).__name__}")
            if seed:
                s["topic"] = seed[0]          # the next episode then takes the next seed
            return _to_script(s)
        print(f"  ↻ episode revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: "
                                                 + " ".join(issues)}]
    raise RuntimeError("Could not get a valid Ollie & Buddy episode after 4 attempts")
