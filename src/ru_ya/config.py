from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT = Path(__file__).resolve().parents[2]


def _find_env_file() -> str | None:
    for candidate in (Path(".env"), _ROOT / ".env"):
        if candidate.exists():
            return str(candidate)
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = ""
    ruya_llm_base_url: str = "https://openrouter.ai/api/v1"
    ruya_llm_api_key: str = ""
    # Reads dreams and matches conditions.
    ruya_llm_model: str = "openai/gpt-6-luna"
    # Extracts rules from books (a one-off job). Empty means "same as above".
    ruya_llm_extract_model: str = ""
    ruya_llm_http_referer: str = "http://localhost:3000"
    ruya_llm_app_title: str = "Ru-ya"
    # Optional second provider for live readings, used only when the first one fails.
    ruya_fallback_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    ruya_fallback_api_key: str = ""
    ruya_fallback_model: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"  # tried in order
    # Optional Whisper-compatible STT (used when browser speech hits network errors)
    ruya_stt_base_url: str = "https://api.openai.com/v1"
    ruya_stt_api_key: str = ""
    ruya_stt_model: str = "whisper-1"
    # False leaves the later dream manuals out: only the Qur'an, authentic hadith and scholars working from them.
    ruya_use_manuals: bool = True
    ruya_authentic_dir: str = str(_ROOT / "data" / "authentic")
    ruya_rules_dir: str = str(_ROOT / "data" / "rules")
    ruya_ocr_enabled: bool = True
    ruya_ocr_lang: str = "ara+eng"
    ruya_tessdata_prefix: str = ""
    ruya_tesseract_cmd: str = ""
    ruya_poppler_path: str = ""
    ruya_corpus_root: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
