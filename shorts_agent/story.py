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

STORY_NICHE = ("True stories about money, business, inventions and human decisions: famous "
               "trades and deals, lucky and unlucky choices, scams that fooled millions, "
               "hyperinflation and money history, people who said no to a fortune, tiny ideas "
               "that made millions. Only real, well-documented events.")

PROMPT = """Theme: {niche}
{topic_line}
{examples_block}
Do NOT repeat any of these previous topics:
{history}

Write ONE story episode in English, 55-75 seconds when read aloud.

Format: Ollie the owl tells Buddy the raccoon a TRUE story. Buddy reacts like the viewer.
1. OLLIE opens with the most surprising fact of the story as the hook (max 12 words),
   e.g. "In 2005, a man traded one red paperclip for a house."
2. BUDDY reacts in disbelief (max 6 words).
3. OLLIE tells the story step by step, in order, with concrete years, amounts, places and
   counters (trade #1, day 3, $1 -> $50,000). 7-11 short lines. Buddy interrupts 2-3 times with
   short funny reactions or the question viewers have.
4. The TWIST: an unexpected, ironic or sad ending that is also true (what happened next).
5. OLLIE ends with the one-line lesson about money or people, as a question or a sharp thought.
   (Do NOT write a sign-off: the closing line is added automatically.)

Rules:
- 13-19 lines, 140-200 words in total. Lines are short and spoken (max 22 words each).
- Only facts you are sure of. If you are not sure about a number or a date, leave it out.
  Never invent names, quotes or amounts. Private people only by first name, as in the press.
- Every line has "image": a picture description for an illustrator, 10-25 English words, of the
  STORY moment (people, objects, place, era, mood), never Buddy or Ollie, never text or logos,
  never real brand names; describe people generically ("a young man in a 2005 hoodie").
- Lines where a year, a counter or an amount matters have "badge": max 14 characters
  ("2005", "TRADE #5", "$1 -> $50,000", "DAY 3"). At most one badge per line, 4-8 in total.
- Title: 2-5 words, intriguing, no clickbait lies (like "Paperclip to a House").
- Description: 1-2 sentences + 3-5 hashtags (#shorts #truestory #money ...).

Return ONLY JSON:
{{"topic": "...", "title": "...", "description": "...", "tags": ["..."],
  "lines": [{{"speaker": "ollie", "text": "...", "image": "...", "badge": "2005"}},
            {{"speaker": "buddy", "text": "...", "image": "..."}}, ...]}}"""

EDITOR = """You are a strict editor of viral story Shorts. Improve this episode so more viewers
watch to the end: the hook is the most shocking true fact (max 12 words), every line moves the
story forward, numbers and years are concrete, Buddy's reactions are short and funny, the twist
lands near the end. Remove anything you are not sure is true. Keep 13-19 lines, 140-200 words,
the same JSON shape, the same topic and the image/badge fields. Do not add a sign-off.

Episode:
{script}

Return ONLY the improved JSON."""


def _problems(s: dict) -> list[str]:
    issues = []
    lines = s.get("lines") or []
    if not 11 <= len(lines) <= 21:
        issues.append(f"Use 13-19 lines (you used {len(lines)}).")
    words = sum(len(l.get("text", "").split()) for l in lines)
    if not 125 <= words <= 215:
        issues.append(f"Use 140-200 words in total (you wrote {words}).")
    for l in lines:
        if l.get("speaker") not in CHARACTERS or not l.get("text") or not l.get("image"):
            issues.append('Every line needs "speaker" ("buddy" or "ollie"), "text" and "image".')
            break
    if lines and lines[0].get("speaker") != "ollie":
        issues.append("Ollie must speak the first line (the hook).")
    if lines and len(lines[0].get("text", "").split()) > 14:
        issues.append("The first line (hook) must be at most 12 words.")
    if any(len(str(l.get("badge") or "")) > 16 for l in lines):
        issues.append("Badges must be at most 14 characters.")
    if not s.get("title") or len(s.get("title", "")) > 60:
        issues.append("Title must be present and short (2-5 words).")
    return issues


def _to_script(s: dict) -> dict:
    scenes = []
    for l in s["lines"]:
        sc = {"speaker": l["speaker"], "text": l["text"].strip(), "image": l["image"].strip(),
              "query": " ".join(re.findall(r"[a-zA-Z]+", l["image"])[:3]) or "money"}
        if l.get("badge"):
            sc["badge"] = str(l["badge"]).strip().upper()[:16]
        scenes.append(sc)
    scenes.append({"speaker": "ollie", "text": CLOSING, "query": "owl reading book",
                   "image": "a wise owl professor reading an old book by candlelight in a cozy library"})
    title = s["title"].strip()
    if not title.lower().endswith("#shorts"):
        title = title[:90] + " #Shorts"
    return {"topic": s["topic"], "title": title, "description": s.get("description", ""),
            "tags": s.get("tags", []), "scenes": scenes, "format": "dialogue", "kind": "story"}


def write_story(cfg: Config, past_topics: list[str], forced_topic: str | None = None,
                examples: list[str] | None = None) -> dict:
    client, model = _client(cfg)
    models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
    history = "\n".join(f"- {t}" for t in past_topics[-80:]) or "- (none yet)"
    topic_line = (f"The story of this episode is: {forced_topic}" if forced_topic
                  else "Choose the story yourself: a real event that makes people say 'no way'.")
    examples_block = ""
    if examples and not forced_topic:
        examples_block = ("\nStory Shorts that already got many views (ideas only, never copy them):\n"
                          + "\n".join(f"- {e}" for e in examples) + "\n")
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": PROMPT.format(niche=STORY_NICHE, topic_line=topic_line,
                                                          examples_block=examples_block,
                                                          history=history)}]
    for attempt in range(3):
        raw = re.sub(r"<think>.*?</think>", "", _chat(client, models, messages), flags=re.DOTALL)
        try:
            s = _extract_json(raw)
            issues = _problems(s)
        except (ValueError, json.JSONDecodeError) as e:
            s, issues = None, [f"Invalid JSON: {e}"]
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
    raise RuntimeError("Could not get a valid story after 3 attempts")
