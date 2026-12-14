"""Step 1 — the 'brain': an LLM picks a topic and writes the Short."""
import json
import re
import time

from openai import APIConnectionError, APIStatusError, OpenAI

from .config import Config

# All of these speak the OpenAI-compatible Chat Completions API.
PROVIDERS = {
    "groq":   ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-flash-latest"),
    "ollama": ("http://localhost:11434/v1", "qwen3:8b"),
    "openai": ("https://api.openai.com/v1", "gpt-5-mini"),
    "anymodel": ("https://anymodel.org/v1", "pg/deepseek-v4.1-flash"),
    "openrouter": ("https://openrouter.ai/api/v1", "deepseek/deepseek-v4.1-flash"),
}


def _client(cfg: Config) -> tuple[OpenAI, str]:
    base_url, model = PROVIDERS.get(cfg.llm_provider, (cfg.llm_base_url, cfg.llm_model))
    if cfg.llm_base_url:
        base_url = cfg.llm_base_url
    if not base_url:
        raise RuntimeError(f"Unknown LLM_PROVIDER '{cfg.llm_provider}': set LLM_BASE_URL")
    api_key = cfg.llm_api_key or ("ollama" if cfg.llm_provider == "ollama" else "")
    if cfg.llm_provider in ("anymodel", "openrouter"):
        import os
        api_key = os.getenv(f"{cfg.llm_provider.upper()}_API_KEY", "").strip() or api_key
    if not api_key:
        raise RuntimeError("Set LLM_API_KEY in .env (free key from console.groq.com/keys "
                           "or aistudio.google.com/apikey)")
    return OpenAI(base_url=base_url, api_key=api_key, max_retries=4, timeout=120), \
        (cfg.llm_model or model)


# If the main model is overloaded (429/5xx), try these before giving up.
FALLBACK_MODELS = {"gemini": ["gemini-flash-lite-latest", "gemini-pro-latest"],
                   "groq": ["llama-3.3-70b-versatile"],
                   "anymodel": ["ds/deepseek-v4-flash", "qwen/qwen3.7-plus", "glm/glm-5.1"],
                   "openrouter": ["qwen/qwen3.7-plus", "z-ai/glm-5.3:free"]}


def _chat(client: OpenAI, models: list[str], messages: list[dict]) -> str:
    last_error = None
    for model in models:
        for attempt in range(3):
            try:
                resp = client.chat.completions.create(model=model, temperature=0.9,
                                                      messages=messages)
                return resp.choices[0].message.content or ""
            except (APIStatusError, APIConnectionError) as e:
                status = getattr(e, "status_code", None)
                if status == 404 and model != models[0]:
                    break  # this fallback model does not exist: try the next one
                if status is not None and status not in (429, 500, 502, 503, 504):
                    raise  # wrong key, bad request, etc.: retrying will not help
                last_error = e
                wait = 20 * (attempt + 1)
                print(f"  ! {model} unavailable ({status or 'connection'}), retry in {wait}s")
                time.sleep(wait)
    raise RuntimeError(f"All models are unavailable right now: {last_error}")

SYSTEM = """You are the head writer of a faceless YouTube Shorts channel.
You write tight, accurate, gripping 45-55 second scripts that are read aloud by a narrator
over visuals. You never invent facts, dates or quotations. If you mention a quote,
use only a famous, well-documented one, otherwise paraphrase. You answer with JSON only."""

PROMPT = """Channel niche: {niche}
Language of the video: {language}

Topics already published (do NOT repeat or closely overlap them):
{history}

{topic_line}
{examples_block}
Write ONE new Short. Requirements:
- 6 to 8 scenes, each scene ONE short sentence (fast, dynamic cuts every ~3 seconds).
  Total narration: 55 to 80 words (spoken length ~20-30 seconds). Count the words.
- Scene 1 is the HOOK: one punchy sentence of at most 10 words that makes people stop
  scrolling — a shocking fact, a bold claim or a direct question to the viewer
  (e.g. "This cave can kill you in ten minutes."). Never start with "Did you know",
  "In this video", greetings or slow context.
- Every next sentence must add a new surprising detail; no filler. End with a short
  twist or a question that makes people want to rewatch or comment.
- Simple spoken language, short sentences, no emojis, no hashtags in narration.
- LOOP: write the last sentence so that it flows naturally back into the first sentence
  when the Short replays (viewers rewatch without noticing the restart), e.g. last line
  "...and that is exactly why" + first line "This cave can kill you in ten minutes."
  Do not end with a goodbye.
- For every scene give a visual search query: {visual_hint}
  Never use names of real people in queries.
- title: max 70 characters, curiosity-driven, no clickbait lies, ends with " #Shorts".
- description: 2-3 sentences + 3-5 relevant hashtags.
- tags: 8-12 short tags.

Return ONLY this JSON:
{{
  "topic": "short topic label",
  "title": "...",
  "description": "...",
  "tags": ["..."],
  "scenes": [{{"text": "narration for this scene", "query": "stock footage query"}}]
}}"""


VISUAL_HINTS = {
    "cartoon": ("1-3 simple English nouns that a library of CARTOON ILLUSTRATIONS will have\n"
                "  (e.g. \"pyramid\", \"robot\", \"brain\", \"light bulb\", \"viking ship\").\n"
                "  Tone: warm, playful storyteller, like a good animated show for the whole family."),
    "stock": ("2-4 concrete visual English words that a stock footage site will have\n"
              "  (e.g. \"foggy forest path\", \"old library books\")."),
}


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("Model did not return JSON")
    return json.loads(match.group(0))


def _problems(script: dict) -> list[str]:
    issues = []
    scenes = script.get("scenes") or []
    if not 5 <= len(scenes) <= 9:
        issues.append(f"Use 6-8 scenes, one short sentence each (you used {len(scenes)}).")
    words = sum(len(s.get("text", "").split()) for s in scenes)
    if not 45 <= words <= 95:
        issues.append(f"Total narration must be 55-80 words (you wrote {words}).")
    if scenes and len(scenes[0].get("text", "").split()) > 14:
        issues.append("Scene 1 (the hook) must be one short sentence of at most 10 words.")
    title = script.get("title", "")
    if not title or len(title) > 100:
        issues.append("Title must be present and at most 70 characters.")
    for s in scenes:
        if not s.get("text") or not s.get("query"):
            issues.append("Every scene needs both 'text' and 'query'.")
            break
    return issues


def write_script(cfg: Config, past_topics: list[str], forced_topic: str | None = None,
                 niche: str | None = None, visual_style: str | None = None,
                 examples: list[str] | None = None) -> dict:
    client, model = _client(cfg)
    history = "\n".join(f"- {t}" for t in past_topics[-60:]) or "- (none yet)"
    topic_line = (f"The topic for this video is: {forced_topic}" if forced_topic
                  else "Choose the topic yourself: pick something surprising and broadly appealing.")
    visual_hint = VISUAL_HINTS.get(visual_style or cfg.visual_style, VISUAL_HINTS["stock"])
    examples_block = ""
    if examples and not forced_topic:
        examples_block = (
            "\nProven ideas: these Shorts on this subject already got millions of views:\n"
            + "\n".join(f"- {e}" for e in examples)
            + "\nThe ones 'on a channel with N subscribers' are the strongest signal: small channels"
              " whose video blew up, so the IDEA did the work, not the channel size."
              "\nFind the common formula of these hits, then make a NEW variation of it that none of them"
              " has done yet (be the first). Write an ORIGINAL script with your own facts and words;"
              " never copy a title or script. Never use real people's names.\n")
    messages = [{"role": "user", "content": PROMPT.format(
        niche=niche or cfg.niche, language=cfg.language, history=history, topic_line=topic_line,
        visual_hint=visual_hint, examples_block=examples_block)}]

    for attempt in range(3):
        models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
        raw = _chat(client, models, [{"role": "system", "content": SYSTEM}, *messages])
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)  # reasoning models
        try:
            script = _extract_json(raw)
            issues = _problems(script)
        except (ValueError, json.JSONDecodeError) as e:
            script, issues = None, [f"Invalid JSON: {e}"]
        if not issues:
            script = _edit_pass(client, models, script)
            if not script["title"].lower().rstrip().endswith("#shorts"):
                script["title"] = script["title"].rstrip()[:90] + " #Shorts"
            return script
        print(f"  ↻ script revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: "
                                                 + " ".join(issues)}]
    raise RuntimeError("Could not get a valid script after 3 attempts")


EDITOR_PROMPT = """You are a strict editor of viral YouTube Shorts. Improve this script so more
viewers watch it to the end and rewatch it. Keep the same topic and the same JSON shape.

Check and fix:
- Scene 1: would a scrolling viewer stop? Make it shorter and more shocking or curious
  (at most 10 words). No "Did you know", no greetings.
- Cut every filler word; each scene one short sentence with a new surprising detail.
- Facts must be true; remove anything doubtful.
- The last sentence must lead naturally back into the first one (seamless loop).
- Title: curiosity-driven, max 70 characters, no lies.
- Keep 6-8 scenes and 55-80 words in total. Keep or improve every "query".

Script:
{script}

Return ONLY the improved JSON."""


def _edit_pass(client, models, script: dict) -> dict:
    """Second pass: an 'editor' sharpens the hook, cuts filler and checks the loop.
    Falls back to the first draft if the edit is broken."""
    try:
        raw = _chat(client, models, [{"role": "system", "content": SYSTEM},
                                     {"role": "user", "content": EDITOR_PROMPT.format(
                                         script=json.dumps(script, ensure_ascii=False))}])
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
        edited = _extract_json(raw)
        if _problems(edited):
            print("   editor pass: result not valid, keeping the first draft")
            return script
        print(f"   editor pass: hook \"{edited['scenes'][0]['text']}\"")
        return edited
    except Exception as e:  # never lose a video because of the editor
        print(f"   editor pass skipped: {type(e).__name__}")
        return script


SERIES_PROMPT = """Create a short ORIGINAL animated story for the whole family, told in 3 parts.
Each part is a separate YouTube Short of about 40-50 seconds. Language: {language}.

Stories already told on the channel (make something different):
{history}

Rules:
- One lovable main hero: an animal or a simple creature (for example a fox, an owl, a turtle,
  a robot, a dragon). No existing characters, brands or real people.
- Part 1 introduces the hero and the problem and ends on a cliffhanger.
  Part 2 makes things harder and ends on a cliffhanger.
  Part 3 resolves the story warmly, with a gentle lesson, and ends with a short question
  to the viewer.
- Each part: 5 to 7 scenes, 100 to 130 words of narration in total. Part 2 and 3 start with
  one short sentence reminding what happened before.
- Simple spoken language, short sentences, no emojis.
- hero_query: 1-2 English words to find cartoon illustrations of the hero (e.g. "fox").
- For every scene, query = 1-3 simple English nouns for a CARTOON ILLUSTRATION library, starting
  with the hero word when the hero is in the scene (e.g. "fox forest", "fox river", "owl night").
- series_title: max 45 characters.

Return ONLY this JSON:
{{
  "series_title": "...",
  "hero_query": "...",
  "description": "2 sentences about the story + 3-5 hashtags",
  "tags": ["8-12 short tags"],
  "parts": [
    {{"scenes": [{{"text": "...", "query": "..."}}]}},
    {{"scenes": [...]}},
    {{"scenes": [...]}}
  ]
}}"""


def _series_problems(series: dict) -> list[str]:
    issues = []
    parts = series.get("parts") or []
    if len(parts) != 3:
        return [f"There must be exactly 3 parts (you gave {len(parts)})."]
    if not series.get("series_title"):
        issues.append("series_title is missing.")
    for n, part in enumerate(parts, 1):
        scenes = part.get("scenes") or []
        words = sum(len(s.get("text", "").split()) for s in scenes)
        if not 4 <= len(scenes) <= 8:
            issues.append(f"Part {n}: use 5-7 scenes (you used {len(scenes)}).")
        if not 75 <= words <= 160:
            issues.append(f"Part {n}: narration must be 100-130 words (you wrote {words}).")
        if any(not s.get("text") or not s.get("query") for s in scenes):
            issues.append(f"Part {n}: every scene needs 'text' and 'query'.")
    return issues


def write_series(cfg: Config, past_series: list[str]) -> dict:
    """Write a 3-part cartoon story; returns three ready scripts in 'parts'."""
    client, model = _client(cfg)
    history = "\n".join(f"- {t}" for t in past_series[-30:]) or "- (none yet)"
    messages = [{"role": "user", "content": SERIES_PROMPT.format(
        language=cfg.language, history=history)}]
    for attempt in range(3):
        models = [model] + [m for m in FALLBACK_MODELS.get(cfg.llm_provider, []) if m != model]
        raw = _chat(client, models, [{"role": "system", "content": SYSTEM}, *messages])
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
        try:
            series = _extract_json(raw)
            issues = _series_problems(series)
        except (ValueError, json.JSONDecodeError) as e:
            series, issues = None, [f"Invalid JSON: {e}"]
        if not issues:
            break
        print(f"  ↻ story revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: "
                                                 + " ".join(issues)}]
    else:
        raise RuntimeError("Could not get a valid story after 3 attempts")

    title = series["series_title"].strip()[:45]
    scripts = []
    for n, part in enumerate(series["parts"], 1):
        scripts.append({
            "topic": f"Story: {title} (part {n}/3)",
            "title": f"{title} | Part {n}/3 #Shorts",
            "description": f"Part {n} of 3. " + series.get("description", ""),
            "tags": list(series.get("tags", [])) + ["cartoon", "story", "animation"],
            "scenes": part["scenes"],
        })
    return {"series_title": title, "hero_query": series.get("hero_query", ""),
            "parts": scripts}
