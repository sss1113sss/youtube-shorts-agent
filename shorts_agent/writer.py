"""Step 1 — the 'brain': an LLM picks a topic and writes the Short."""
import json
import re

from openai import OpenAI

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
    return OpenAI(base_url=base_url, api_key=api_key), (cfg.llm_model or model)

SYSTEM = """You are the head writer of a faceless YouTube Shorts channel.
You write tight, accurate, gripping 45-55 second scripts that are read aloud by a narrator
over stock footage. You never invent facts, dates or quotations. If you mention a quote,
use only a famous, well-documented one, otherwise paraphrase. You answer with JSON only."""

PROMPT = """Channel niche: {niche}
Language of the video: {language}

Topics already published (do NOT repeat or closely overlap them):
{history}

{topic_line}

Write ONE new Short. Requirements:
- 5 to 7 scenes. Scene 1 is a hook of at most 12 words that creates curiosity.
- Total narration across all scenes: 110 to 145 words (spoken length ~45-55 seconds).
- Simple spoken language, short sentences, no emojis, no hashtags in narration.
- The last scene ends with a short question to the viewer that invites comments.
- For every scene give a stock-footage search query: 2-4 concrete visual English words
  that a stock site like Pexels will have (e.g. "foggy forest path", "old library books").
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
    if not 100 <= words <= 155:
        issues.append(f"Total narration must be 110-145 words (you wrote {words}).")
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
    messages = [{"role": "user", "content": PROMPT.format(
        niche=cfg.niche, language=cfg.language, history=history, topic_line=topic_line)}]

    for attempt in range(3):
        resp = client.chat.completions.create(
            model=model, temperature=0.9,
            messages=[{"role": "system", "content": SYSTEM}, *messages])
        raw = resp.choices[0].message.content or ""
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
