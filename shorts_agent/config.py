"""All settings come from environment variables (or a .env file)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass
class Config:
    # --- Content ---
    niche: str = field(default_factory=lambda: _env(
        "CHANNEL_NICHE",
        "History in cartoons: short, fun and accurate stories about ancient civilizations, "
        "famous inventions, legendary explorers and turning points of world history, "
        "told like a friendly storyteller for curious kids and adults",
    ))
    # cartoon = illustrations + animation clips with camera motion; stock = real footage
    visual_style: str = field(default_factory=lambda: _env("VISUAL_STYLE", "cartoon").lower())
    language: str = field(default_factory=lambda: _env("VIDEO_LANGUAGE", "English"))
    # LLM provider: groq (free) | gemini (free) | ollama (local, free) | openai | custom
    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "gemini").lower())
    llm_model: str = field(default_factory=lambda: _env("LLM_MODEL"))       # empty = preset default
    llm_base_url: str = field(default_factory=lambda: _env("LLM_BASE_URL"))  # only for "custom"
    llm_api_key: str = field(default_factory=lambda: _env("LLM_API_KEY"))

    # --- Voice (edge-tts, free) ---
    voice: str = field(default_factory=lambda: _env("TTS_VOICE", "en-US-AndrewNeural"))
    voice_rate: str = field(default_factory=lambda: _env("TTS_RATE", "+8%"))

    # --- Visuals ---
    pexels_api_key: str = field(default_factory=lambda: _env("PEXELS_API_KEY"))
    font: str = field(default_factory=lambda: _env("SUBTITLE_FONT", "DejaVu Sans"))
    music_volume: float = field(default_factory=lambda: float(_env("MUSIC_VOLUME", "0.11")))

    # --- YouTube ---
    privacy_status: str = field(default_factory=lambda: _env("PRIVACY_STATUS", "public"))
    category_id: str = field(default_factory=lambda: _env("YT_CATEGORY_ID", "27"))  # 27 = Education
    contains_synthetic_media: bool = field(
        default_factory=lambda: _env("CONTAINS_SYNTHETIC_MEDIA", "false").lower() == "true")
    client_secret_file: Path = field(
        default_factory=lambda: ROOT / _env("YT_CLIENT_SECRET_FILE", "client_secret.json"))
    token_file: Path = field(default_factory=lambda: ROOT / _env("YT_TOKEN_FILE", "token.json"))

    # --- Paths ---
    output_dir: Path = ROOT / "output"
    history_file: Path = ROOT / "data" / "history.json"
    music_dir: Path = ROOT / "assets" / "music"

    # Video format (YouTube Shorts: vertical, <= 60 s is safest)
    width: int = 1080
    height: int = 1920
    fps: int = 30
