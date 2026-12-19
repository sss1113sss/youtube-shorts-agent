"""Dialogue Shorts: naive Buddy (a young guy) believes a label, a habit or an ad;
wise Ollie (an older mentor) shows him how it really works (origin story + facts + practical truth).

Channel tagline: "Buddy believes. Ollie checks."
"""
import json
import re

from .config import Config
from .writer import FALLBACK_MODELS, _chat, _client, _extract_json

CHARACTERS = {
    # speaker id: (name on screen, Kokoro voice (fallback), caption colour in ASS &HBBGGRR&)
    "buddy": ("Buddy", "am_michael", "&H00FFD24C&"),  # light blue
    "ollie": ("Ollie", "bm_george", "&H0000D2FF&"),   # warm yellow-orange
}
# Human neural voices (Microsoft Edge TTS), tried first; Kokoro is the fallback (user, 12-15:
# "make the heroes people and the voices more human").
EDGE_VOICES = {"buddy": "en-US-AndrewNeural", "ollie": "en-US-ChristopherNeural",
               "narrator": "en-US-GuyNeural"}   # format v2: Ollie narrates alone (Guy picked by the user, 12-19)
CLOSING = "Buddy believes. Ollie checks. Follow, and don't get fooled."

SYSTEM = """You are the head writer of "Ollie Checks", an English YouTube Shorts channel with
two hosts (people, not animals):
- BUDDY, a cheerful, naive 25-year-old guy who believes labels, ads, habits and things
  "everybody knows".
- OLLIE, a calm, witty 60-year-old mentor (a retired businessman with a grey beard and round
  glasses) who checks everything and explains how it really works.
Their running joke: "Buddy believes. Ollie checks."
You write tight, natural, funny dialogue. You never invent facts, numbers, dates, names or
quotations: use only well-documented facts. Never attack a specific company or brand by name;
talk about the product type or industry practice instead. Never give medical, legal or financial
advice beyond simple, widely accepted safety tips ("see a doctor if it hurts")."""

PROMPT = """Theme of this episode: {niche}
{topic_line}
{examples_block}
Do NOT repeat any of these previous topics:
{history}

Write ONE dialogue episode in English, 45-70 seconds when read aloud.

Structure (each line is spoken by one character):
1. BUDDY opens with a confident, everyday claim, habit or label he believes (the hook,
   at most 12 words, something viewers also do or believe).
2. OLLIE challenges it with a short, curious question ("Buddy, who told you that?").
3. BUDDY defends it naively, often quoting the name, label or ad.
4. OLLIE tells the surprising origin story or the trick behind it (when, where, why),
   in 2-4 short lines, with Buddy reacting in between ("Wait, what?").
5. OLLIE gives the real, practical truth (what actually works) in 1-2 lines.
6. BUDDY asks the practical question viewers have; OLLIE answers in one line.
7. OLLIE ends with a short thought-provoking question about habits we never check.
   (Do NOT write a sign-off: the closing line is added automatically.)

Rules:
- 11-17 lines, 110-170 words in total. Lines are short and spoken (max 22 words each).
- Buddy is lovable, never stupid-mean; Ollie is kind, never preachy.
- Every line has a "query": 1-3 simple English words for a cartoon illustration of what the line
  is about (objects, places, animals), never people's names or brands.
- Title: curiosity-driven, max 70 characters, no lies, no clickbait about health.
- Description: 1-2 sentences + 3-5 hashtags (#shorts #mythbusting ...).

Return ONLY JSON:
{{"topic": "...", "title": "...", "description": "...", "tags": ["..."],
  "lines": [{{"speaker": "buddy", "text": "...", "query": "..."}}, ...]}}"""

EDITOR = """You are a strict editor of viral dialogue Shorts. Improve this episode so more viewers
watch to the end: sharper hook from Buddy (max 12 words), no filler, each Ollie line adds a new
surprising fact, Buddy's reactions are short and funny, every fact is accurate and safe
(remove anything doubtful), no brand names. Keep 11-17 lines, 110-170 words, the same JSON shape
and the same topic. Do not add a sign-off.

Episode:
{script}

Return ONLY the improved JSON."""


def _problems(s: dict) -> list[str]:
    issues = []
    lines = s.get("lines") or []
    if not 9 <= len(lines) <= 19:
        issues.append(f"Use 11-17 lines (you used {len(lines)}).")
    words = sum(len(l.get("text", "").split()) for l in lines)
    if not 95 <= words <= 185:
        issues.append(f"Use 110-170 words in total (you wrote {words}).")
    for l in lines:
        if l.get("speaker") not in CHARACTERS or not l.get("text") or not l.get("query"):
            issues.append('Every line needs "speaker" ("buddy" or "ollie"), "text" and "query".')
            break
    if lines and lines[0].get("speaker") != "buddy":
        issues.append("Buddy must speak the first line (the hook).")
    if lines and len(lines[0].get("text", "").split()) > 14:
        issues.append("The first line (hook) must be at most 12 words.")
    if not s.get("title") or len(s.get("title", "")) > 100:
        issues.append("Title must be present and at most 70 characters.")
    return issues


def _to_script(s: dict) -> dict:
    """Dialogue -> the scene list the rest of the pipeline uses, plus the fixed closing line."""
    scenes = [{"speaker": l["speaker"], "text": l["text"].strip(), "query": l["query"]}
              for l in s["lines"]]
    scenes.append({"speaker": "ollie", "text": CLOSING, "query": "owl reading book"})
    title = s["title"].strip()
    if not title.lower().endswith("#shorts"):
        title = title[:90] + " #Shorts"
    return {"topic": s["topic"], "title": title, "description": s.get("description", ""),
            "tags": s.get("tags", []), "scenes": scenes, "format": "dialogue"}


def write_dialogue(cfg: Config, past_topics: list[str], forced_topic: str | None = None,
                   niche: str = "", examples: list[str] | None = None) -> dict:
    client, model = _client(cfg)
    models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
    history = "\n".join(f"- {t}" for t in past_topics[-80:]) or "- (none yet)"
    topic_line = (f"The topic of this episode is: {forced_topic}" if forced_topic
                  else "Choose the topic yourself: something millions of people believe or do every day.")
    examples_block = ""
    if examples and not forced_topic:
        examples_block = ("\nShorts on similar subjects that already got millions of views (ideas only,"
                          " never copy them; small channels that blew up are the strongest signal):\n"
                          + "\n".join(f"- {e}" for e in examples) + "\n")
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": PROMPT.format(niche=niche, topic_line=topic_line,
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
            try:  # editor pass; keep the first draft if the edit is broken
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
        print(f"  ↻ dialogue revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: "
                                                 + " ".join(issues)}]
    raise RuntimeError("Could not get a valid dialogue after 3 attempts")
