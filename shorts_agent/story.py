"""Story episodes: Ollie tells Buddy a TRUE, well-documented story about money, business or
an invention, with years and counters on screen and an ironic twist at the end.

Inspired by small channels that blew up with "a wise mentor tells a real money story" Shorts.
Every scene gets its own AI-drawn illustration (see shorts_agent/aiart.py).
"""
import json
import re

from .config import Config
from .dialogue import CHARACTERS, CLOSING, SYSTEM
from .writer import FALLBACK_MODELS, _chat, _client, _extract_json

STORY_NICHE = ("True stories about money, business, marketing and human psychology: how famous "
               "companies and products really started, founders who lost everything to a handshake, "
               "marketing tricks that changed what everyone buys, bans that made things famous, "
               "people who started late and won, famous trades and deals, scams that fooled millions, "
               "money history. Each story reveals a detail people usually don't know and ends with a "
               "lesson about how WE think and decide. Only real, well-documented events.")

PROMPT = """Theme: {niche}
{topic_line}
{examples_block}
Do NOT repeat any of these previous topics:
{history}

Also NEVER use these stories: they are already viral hits of other channels, and retelling them
looks like copied content: the red paperclip traded for a house, Ronald Wayne selling his Apple
stake, the McDonald brothers and Ray Kroc, bottled water from the tap, Barbie's first marketing,
GTA and the people who wanted it banned, Colonel Sanders starting KFC late, Flappy Bird's creator,
Germany 1923 hyperinflation, the Spanish prisoner scam, the Pet Rock, bubble wrap's invention,
the man who sold the Eiffel Tower. Choose a less-known true story that most viewers have not
heard yet (it can be about a famous company, but a different, surprising episode of it).

Write ONE story episode in English, 100-140 seconds when read aloud (long Shorts work best
for true stories: viewers stay to the end if every line moves the story).

Format: Ollie (a calm 60-year-old mentor) tells Buddy (a curious 25-year-old guy) a TRUE story.
Buddy reacts like the viewer.
1. OLLIE opens with the most surprising fact of the story as the hook (max 10 words, with a
   concrete number, amount or year, no greeting, no "did you know"). It is also shown as big
   text on the first frame, so it must make sense alone, e.g. "This man turned down $44 million
   for a pebble." It must be true.
2. BUDDY reacts in disbelief (max 6 words).
3. OLLIE tells the story step by step, in order, with concrete years, amounts, places and
   counters (trade #1, day 3, $1 -> $50,000). Build tension: a promise, a deal, a mistake, a
   turn. Buddy interrupts 4-6 times with short funny reactions or the question viewers have.
   Around the middle add a mini cliffhanger ("And then one man walked in...").
4. The TWIST: an unexpected, ironic or sad ending that is also true (what happened next).
5. OLLIE turns it to the viewer: the psychology behind it (why people fall for it, why it
   works) in 1-2 lines, then ends with a direct question to the viewer that invites comments
   ("Would you have signed?", "What are you not starting because you think it's too late?").
   (Do NOT write a sign-off: the closing line is added automatically.)

Rules:
- 22-32 lines, 250-340 words in total. Lines are short and spoken (max 22 words each).
- Only facts you are sure of. If you are not sure about a number or a date, leave it out.
  Never invent names, quotes or amounts. Private people only by first name, as in the press.
- Every line has "image": a picture description for an illustrator, 10-25 English words, of the
  STORY moment (people, objects, place, era, mood), never Buddy or Ollie, never text or logos,
  never real brand names; describe people generically ("a young man in a 2005 hoodie").
- Real companies and people may be named (it is history), but stay factual and fair: no insults,
  no claims you are not sure of. Pictures still never show logos or brand names.
- Lines where a year, a counter or an amount matters have "badge": max 14 characters
  ("2005", "TRADE #5", "$1 -> $50,000", "DAY 3"). At most one badge per line, 5-10 in total.
- Title: one punchy sentence, max 70 characters, a paradox or a "you" hook, true, no clickbait
  lies. Examples of the style: "They sold you water from your own tap", "The ban that made a game
  famous", "Two brothers trusted a handshake and lost everything".
- Description: 1-2 sentences + 3-5 hashtags (#shorts #truestory #money ...).

Return ONLY JSON:
{{"topic": "...", "title": "...", "description": "...", "tags": ["..."],
  "lines": [{{"speaker": "ollie", "text": "...", "image": "...", "badge": "2005"}},
            {{"speaker": "buddy", "text": "...", "image": "..."}}, ...]}}"""

EDITOR = """You are a strict editor of viral story Shorts. Improve this episode so more viewers
watch to the end: the hook is the most shocking true fact (max 10 words, with a number), every line moves the
story forward, numbers and years are concrete, Buddy's reactions are short and funny, the twist
lands near the end, the last line is a question to the viewer. Remove anything you are not sure
is true. Keep 22-32 lines, 250-340 words,
the same JSON shape, the same topic and the image/badge fields. Do not add a sign-off.

Episode:
{script}

Return ONLY the improved JSON."""


def _problems(s: dict) -> list[str]:
    issues = []
    lines = s.get("lines") or []
    if not 20 <= len(lines) <= 34:
        issues.append(f"Use 22-32 lines (you used {len(lines)}).")
    words = sum(len(l.get("text", "").split()) for l in lines)
    if not 230 <= words <= 360:
        issues.append(f"Use 250-340 words in total (you wrote {words}).")
    for l in lines:
        if l.get("speaker") not in CHARACTERS or not l.get("text") or not l.get("image"):
            issues.append('Every line needs "speaker" ("buddy" or "ollie"), "text" and "image".')
            break
    if lines and lines[0].get("speaker") != "ollie":
        issues.append("Ollie must speak the first line (the hook).")
    if lines and len(lines[0].get("text", "").split()) > 11:
        issues.append("The first line (hook) must be at most 10 words, with a number or year.")
    if any(len(str(l.get("badge") or "")) > 16 for l in lines):
        issues.append("Badges must be at most 14 characters.")
    if not s.get("title") or len(s.get("title", "")) > 80:
        issues.append("Title must be present and at most 70 characters.")
    return issues


def _to_script(s: dict) -> dict:
    scenes = []
    for l in s["lines"]:
        sc = {"speaker": l["speaker"], "text": l["text"].strip(), "image": l["image"].strip(),
              "query": " ".join(re.findall(r"[a-zA-Z]+", l["image"])[:3]) or "money"}
        if l.get("badge"):
            sc["badge"] = str(l["badge"]).strip().upper()[:16]
        scenes.append(sc)
    scenes.append({"speaker": "ollie", "text": CLOSING, "query": "old man reading book",
                   "image": "a wise grey-bearded man with round glasses and a tweed jacket closes an "
                            "old book and smiles in a cozy library by candlelight"})
    title = s["title"].strip()
    if not title.lower().endswith("#shorts"):
        title = title[:90] + " #Shorts"
    return {"topic": s["topic"], "title": title, "description": s.get("description", ""),
            "tags": s.get("tags", []), "scenes": scenes, "format": "dialogue", "kind": "story"}


HOOK_ISSUE = "The first line (hook) must be at most 10 words, with a number or year."
ATTEMPTS = 5


def _soft_ok(s: dict, issues: list[str]) -> bool:
    """True when the only problems are cosmetic: a hook a bit too long or a word count a bit
    off. Such a script is still publishable, so it is better than failing the whole run."""
    for issue in issues:
        if issue == HOOK_ISSUE:
            continue
        if issue.startswith("Use 250-340 words"):
            words = sum(len(l.get("text", "").split()) for l in s.get("lines") or [])
            if 190 <= words <= 420:
                continue
        return False
    return True


def _shorten_hook(client, models: list[str], s: dict) -> dict:
    """Ask for a shorter hook only (a tiny request), keep the rest of the script as it is."""
    hook = s["lines"][0]["text"]
    try:
        raw = _chat(client, models, [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "Rewrite this opening line of a true story so it has at most "
                                        "10 words and keeps its number or year and its meaning. Return "
                                        f"ONLY the new line, no quotes.\n\n{hook}"}])
        new = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip().strip('"').splitlines()
        new = new[0].strip() if new else ""
        if new and len(new.split()) <= 11:
            s["lines"][0]["text"] = new
            print(f"   hook shortened: {new}")
    except Exception as e:
        print(f"   hook shortening skipped: {type(e).__name__}")
    return s


def write_story(cfg: Config, past_topics: list[str], forced_topic: str | None = None,
                examples: list[str] | None = None) -> dict:
    client, model = _client(cfg)
    models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
    history = "\n".join(f"- {t}" for t in past_topics[-80:]) or "- (none yet)"
    topic_line = (f"The story of this episode is: {forced_topic}" if forced_topic
                  else "Choose the story yourself: a real event that makes people say 'no way'.")
    examples_block = ""
    if examples and not forced_topic:
        examples_block = ("\nStory Shorts that already got many views. Learn only WHY they work (hook, pace, twist); never retell the same story or reuse their titles:\n"
                          + "\n".join(f"- {e}" for e in examples) + "\n")
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": PROMPT.format(niche=STORY_NICHE, topic_line=topic_line,
                                                          examples_block=examples_block,
                                                          history=history)}]
    best = None                          # publishable script with only cosmetic problems
    for attempt in range(ATTEMPTS):
        raw = re.sub(r"<think>.*?</think>", "", _chat(client, models, messages), flags=re.DOTALL)
        try:
            s = _extract_json(raw)
            issues = _problems(s)
        except (ValueError, json.JSONDecodeError) as e:
            s, issues = None, [f"Invalid JSON: {e}"]
        if issues == [HOOK_ISSUE]:
            s = _shorten_hook(client, models, s)
            issues = _problems(s)
        if issues and s is not None and _soft_ok(s, issues) and (best is None or len(issues) < len(best[1])):
            best = (s, issues)
        if not issues:
            try:
                raw2 = _chat(client, models, [{"role": "system", "content": SYSTEM},
                                              {"role": "user", "content": EDITOR.format(
                                                  script=json.dumps(s, ensure_ascii=False))}])
                edited = _extract_json(re.sub(r"<think>.*?</think>", "", raw2, flags=re.DOTALL))
                if not _problems(edited):
                    s = edited
                    print("   editor pass: ok")
            except Exception as e:
                print(f"   editor pass skipped: {type(e).__name__}")
            return _to_script(s)
        print(f"  ↻ story revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: "
                                                 + " ".join(issues)}]
    if best is not None:
        print(f"  ✓ using the best story so far despite: {' '.join(best[1])}")
        return _to_script(best[0])
    raise RuntimeError(f"Could not get a valid story after {ATTEMPTS} attempts")
