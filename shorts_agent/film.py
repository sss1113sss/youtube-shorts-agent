"""Film episodes (since 2026-12-14, modelled on the Russian channel @knyaz_razvodov):
a short cartoon film about an everyday money trap. Characters ACT inside the scenes (a cashier,
a salesman, a scammer on the phone...), each with their own voice. Buddy the raccoon is the hero
who almost gets fooled; Ollie the owl appears only at the turn, like a wise mentor, and explains
the real rule, which is shown as a big fact plate. No narrator talking over pictures, no character
stickers: only small captions.

VIDEO_FORMAT=film turns it on (see main.regular_script).
"""
import json
import re

from .config import Config
from .writer import FALLBACK_MODELS, _chat, _client, _extract_json

# role id -> Kokoro voice. Buddy and Ollie keep their voices from the earlier episodes.
ROLES = {
    "buddy": "am_michael",    # naive, upbeat young guy (the hero)
    "ollie": "bm_george",     # calm older mentor
    "man": "am_michael",
    "man2": "am_onyx",
    "woman": "af_heart",
    "woman2": "bf_emma",
    "oldman": "bm_daniel",
    "kid": "af_sky",
    "phone": "am_echo",       # a voice on the phone / a scammer
}
CAST = {
    "buddy": ("Buddy, a friendly 25-year-old man with messy brown hair, light stubble, big curious "
              "eyes and an open smile, NO glasses, wearing a green hoodie"),
    "ollie": ("Ollie, a calm wise 60-year-old man with short grey hair, a neat grey beard, round "
              "glasses and a brown tweed jacket over a cream turtleneck"),
}
CLOSING = "Buddy believes. Ollie checks. Follow, and don't get fooled."

SYSTEM = """You are the head writer of "Ollie Checks", an English YouTube Shorts cartoon series
about everyday money traps: sneaky prices, fees, "free" trials, sales tricks, scams, shop rules.
World: a cozy cartoon city with two human heroes:
- BUDDY, a cheerful, kind, trusting 25-year-old guy. He is the one who almost gets fooled, like all of us.
- OLLIE, a calm, witty 60-year-old mentor (grey beard, round glasses) who knows how every trick works. He appears at the turn of the story,
  like a wise mentor, explains the real rule in plain words and saves the day.
You write tight, funny, film-like scenes with natural spoken lines. You never invent facts,
numbers, laws or quotations: use only well-documented, widely known facts and consumer rules, and
state them carefully ("in most US states", "in the UK", "usually"). Never name or attack a real
company or brand; describe the type of shop or service instead. No medical advice."""

PROMPT = """{topic_line}
{examples_block}
Do NOT repeat any of these previous topics:
{history}

Write ONE episode as a short cartoon FILM in English, 55-80 seconds when spoken.

How it works (like a viral series where characters act, not a lecture):
1. HOOK (first scene, max 12 words): we drop straight into a conflict in a real place. Someone
   pressures Buddy: a cashier, a salesman, a manager, a voice on the phone ("You broke it, you pay
   for it. Forty dollars!"). The viewer must feel "that happened to me".
2. Buddy is confused and almost gives in (1-3 short lines, he believes it).
3. The turn: OLLIE appears in the scene ("Not so fast, Buddy.") and asks one sharp question.
4. Ollie explains how the trick really works in 2-4 short lines with ONE concrete, well-documented
   fact (how the trick works, a famous study, a widely known rule). This scene gets the "plate".
   Prefer tricks and psychology you are certain about (anchor prices, decoy sizes, drip pricing,
   shrinkflation, "free" trials, fake urgency, phone-scam scripts) over specific laws. Mention a
   law only if you are certain it is CURRENT and say where it applies; never invent numbers of
   days, percentages or fines.
5. Buddy uses it; the other character backs down or the trick fails (a small, satisfying win,
   maybe funny).
6. Ollie's last line: one practical tip the viewer can use today, then a short question to the
   viewer that invites comments. (Do NOT write a sign-off: the closing line is added automatically.)

Rules:
- 12-19 scenes, 120-190 words in total. Every scene is ONE spoken line (max 20 words) by one
  speaker. Speakers: "buddy", "ollie", "man", "man2", "woman", "woman2", "oldman", "kid", "phone"
  (a voice on the phone). Ollie speaks only after the turn (at most 7 lines). No narrator.
- Every scene has "image": a film shot for an illustrator, 15-35 English words: camera shot
  (close-up / wide shot / over-the-shoulder), place, who is in the frame and what they do, mood.
  Describe other people generically ("a stern store security guard in a black uniform").
  Never text, signs with words, logos or brand names in the picture.
- Every scene has "cast": which of the two heroes are VISIBLE in that shot: [], ["buddy"],
  ["ollie"] or ["buddy", "ollie"]. Ollie is visible only after he appears; several shots should
  show only the other people, objects or places, like a real film.
- Every scene has "motion": what moves in the shot, 5-15 words ("the guard leans in and points
  at the broken jar").
- Exactly ONE scene (where Ollie gives the key fact) has "plate": {{"big": "max 22 characters",
  "small": "max 40 characters"}} — the rule as a big on-screen card, e.g. {{"big": "NOT PAID YET?",
  "small": "The store carries the risk"}}.
- Title: the situation as a question or a sharp claim, max 70 characters, true
  ("Broke a jar in a store - do you have to pay?").
- Description: 2-3 sentences that state the fact and where it comes from (the rule or study),
  then 3-5 hashtags (#shorts #moneytips #consumerrights ...).

Return ONLY JSON:
{{"topic": "...", "title": "...", "description": "...", "tags": ["..."],
  "scenes": [{{"speaker": "man", "text": "...", "image": "...", "cast": ["buddy"],
               "motion": "...", "plate": null}}, ...]}}"""

FACTCHECK = """You are a careful fact-checker for a consumer-education cartoon. Check every factual
claim in this episode (rules, laws, numbers, history, how a trick works). For each claim ask: is it
well documented and CURRENT (December 2026)? If a claim is doubtful, outdated or too specific
(an exact number of days, a percentage, a fine), rewrite it into a statement that is surely true
(for example "shops are not allowed to invent a fake old price" instead of an exact day count), or
remove it. Keep the story, the jokes, the JSON shape, 12-19 scenes and exactly one "plate" (fix
the plate text too). Also fix the description so it states only what is surely true.

Episode:
{script}

Return ONLY the corrected JSON."""

EDITOR = """You are a strict editor of viral cartoon-film Shorts. Make this episode stronger so
viewers watch to the end: the first line is a real conflict (max 12 words), every line is short
and natural, Buddy is lovable, Ollie appears at the turn and gives ONE clear, correct fact, the win
is satisfying, the last line is a practical tip plus a question to the viewer. Remove anything
you are not sure is true or that names a real brand. Keep 12-19 scenes, 120-190 words, the same
JSON shape and topic, exactly one "plate". Do not add a sign-off.

Episode:
{script}

Return ONLY the improved JSON."""


def _problems(s: dict) -> list[str]:
    issues = []
    scenes = s.get("scenes") or []
    if not 11 <= len(scenes) <= 21:
        issues.append(f"Use 12-19 scenes (you used {len(scenes)}).")
    words = sum(len(str(x.get("text", "")).split()) for x in scenes)
    if not 105 <= words <= 205:
        issues.append(f"Use 120-190 words in total (you wrote {words}).")
    for x in scenes:
        if x.get("speaker") not in ROLES or not x.get("text") or not x.get("image"):
            issues.append('Every scene needs a known "speaker", "text" and "image".')
            break
        if not isinstance(x.get("cast", []), list) or any(c not in CAST for c in x.get("cast") or []):
            issues.append('"cast" must be a list with only "buddy" and/or "ollie".')
            break
    if scenes and scenes[0].get("speaker") == "ollie":
        issues.append("Ollie must not speak first: open with the conflict.")
    if scenes and len(str(scenes[0].get("text", "")).split()) > 14:
        issues.append("The first line (hook) must be at most 12 words.")
    plates = [x for x in scenes if isinstance(x.get("plate"), dict) and x["plate"].get("big")]
    if len(plates) != 1:
        issues.append(f'Exactly one scene must have a "plate" (found {len(plates)}).')
    if not s.get("title") or len(s.get("title", "")) > 90:
        issues.append("Title must be present and at most 70 characters.")
    return issues


def _query(text: str) -> str:
    return " ".join(re.findall(r"[a-zA-Z]+", text)[:3]) or "city street"


def _to_script(s: dict) -> dict:
    scenes = []
    for x in s["scenes"]:
        sc = {"speaker": x["speaker"], "voice": ROLES[x["speaker"]], "text": x["text"].strip(),
              "image": x["image"].strip(), "cast": [c for c in (x.get("cast") or []) if c in CAST],
              "motion": (x.get("motion") or "").strip(), "query": _query(x["image"])}
        p = x.get("plate")
        if isinstance(p, dict) and p.get("big"):
            sc["plate"] = {"big": str(p["big"]).strip()[:26],
                           "small": str(p.get("small") or "").strip()[:48]}
        scenes.append(sc)
    scenes.append({"speaker": "ollie", "voice": ROLES["ollie"], "text": CLOSING, "cast": ["ollie"],
                   "image": "medium shot, Ollie, the grey-bearded mentor with round glasses, winks at the camera on a cozy city street "
                            "at sunset, Buddy waves happily behind him",
                   "motion": "Ollie winks and raises his magnifying glass, Buddy waves",
                   "query": "old man winking"})
    scenes[-1]["cast"] = ["ollie", "buddy"]
    title = s["title"].strip()
    if not title.lower().endswith("#shorts"):
        title = title[:90] + " #Shorts"
    return {"topic": s["topic"], "title": title, "description": s.get("description", ""),
            "tags": s.get("tags", []), "scenes": scenes, "format": "film", "kind": "film"}


def write_film(cfg: Config, past_topics: list[str], forced_topic: str | None = None,
               examples: list[str] | None = None) -> dict:
    client, model = _client(cfg)
    models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
    history = "\n".join(f"- {t}" for t in past_topics[-80:]) or "- (none yet)"
    topic_line = (f"The situation of this episode is: {forced_topic}" if forced_topic
                  else "Choose the situation yourself: an everyday money trap millions of people "
                       "fall into (shops, cafes, travel, subscriptions, phone scams, prices).")
    examples_block = ""
    if examples and not forced_topic:
        examples_block = ("\nShorts that already got many views (ideas only, never copy them):\n"
                          + "\n".join(f"- {e}" for e in examples) + "\n")
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": PROMPT.format(topic_line=topic_line,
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
            try:
                raw3 = _chat(client, models, [{"role": "system", "content": SYSTEM},
                                              {"role": "user", "content": FACTCHECK.format(
                                                  script=json.dumps(s, ensure_ascii=False))}])
                checked = _extract_json(re.sub(r"<think>.*?</think>", "", raw3, flags=re.DOTALL))
                if not _problems(checked):
                    s = checked
                    print("   fact check: ok")
            except Exception as e:
                print(f"   fact check skipped: {type(e).__name__}")
            return _to_script(s)
        print(f"  ↻ film revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: "
                                                 + " ".join(issues)}]
    raise RuntimeError("Could not get a valid film episode after 3 attempts")
