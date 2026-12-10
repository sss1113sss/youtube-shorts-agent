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
}


def _client(cfg: Config) -> tuple[OpenAI, str]:
    base_url, model = PROVIDERS.get(cfg.llm_provider, (cfg.llm_base_url, cfg.llm_model))
    if cfg.llm_base_url:
        base_url = cfg.llm_base_url
    if not base_url:
        raise RuntimeError(f"Unknown LLM_PROVIDER '{cfg.llm_provider}': set LLM_BASE_URL")
    api_key = cfg.llm_api_key or ("ollama" if cfg.llm_provider == "ollama" else "")
    if not api_key:
        raise RuntimeError("Set LLM_API_KEY in .env (free key from console.groq.com/keys "
                           "or aistudio.google.com/apikey)")
    return OpenAI(base_url=base_url, api_key=api_key, max_retries=4, timeout=120), \
        (cfg.llm_model or model)


# If the main model is overloaded (429/5xx), try these before giving up.
FALLBACK_MODELS = {"gemini": ["gemini-flash-lite-latest", "gemini-pro-latest"],
                   "groq": ["llama-3.3-70b-versatile"]}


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

Write ONE new Short. Requirements:
- 5 to 7 scenes. Scene 1 is a hook of at most 12 words that creates curiosity.
- Total narration across all scenes: 120 to 140 words, about 8-10 sentences
  (spoken length ~45-55 seconds). Count the words before answering: short scripts are rejected.
- Simple spoken language, short sentences, no emojis, no hashtags in narration.
- The last scene ends with a short question to the viewer that invites comments.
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
                "  (e.g. \"pyramid\", \"pharaoh\", \"viking ship\", \"knight castle\", \"roman soldier\").\n"
                "  Tone: warm, playful storyteller, like a good animated history show for the whole family."),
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
    if not 4 <= len(scenes) <= 8:
        issues.append(f"Use 5-7 scenes (you used {len(scenes)}).")
    words = sum(len(s.get("text", "").split()) for s in scenes)
    if not 80 <= words <= 160:
        issues.append(f"Total narration must be 120-140 words (you wrote {words}).")
    title = script.get("title", "")
    if not title or len(title) > 100:
        issues.append("Title must be present and at most 70 characters.")
    for s in scenes:
        if not s.get("text") or not s.get("query"):
            issues.append("Every scene needs both 'text' and 'query'.")
            break
    return issues


def write_script(cfg: Config, past_topics: list[str], forced_topic: str | None = None) -> dict:
    client, model = _client(cfg)
    history = "\n".join(f"- {t}" for t in past_topics[-60:]) or "- (none yet)"
    topic_line = (f"The topic for this video is: {forced_topic}" if forced_topic
                  else "Choose the topic yourself: pick something surprising and broadly appealing.")
    visual_hint = VISUAL_HINTS.get(cfg.visual_style, VISUAL_HINTS["stock"])
    messages = [{"role": "user", "content": PROMPT.format(
        niche=cfg.niche, language=cfg.language, history=history, topic_line=topic_line,
        visual_hint=visual_hint)}]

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
            if not script["title"].lower().rstrip().endswith("#shorts"):
                script["title"] = script["title"].rstrip()[:90] + " #Shorts"
            return script
        print(f"  ↻ script revision {attempt + 1}: {' '.join(issues)}")
        messages += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": "Fix these problems and return the full JSON again: "
                                                 + " ".join(issues)}]
    raise RuntimeError("Could not get a valid script after 3 attempts")
