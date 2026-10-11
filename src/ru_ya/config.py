from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> str | None:
    for candidate in (Path(".env"), Path(__file__).resolve().parents[2] / ".env"):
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
    ruya_llm_model: str = "openai/gpt-4o-mini"
    ruya_llm_http_referer: str = "http://localhost:3000"
    ruya_llm_app_title: str = "Ru-ya"
    # Optional Whisper-compatible STT (used when browser speech hits network errors)
    ruya_stt_base_url: str = "https://api.openai.com/v1"
    ruya_stt_api_key: str = ""
    ruya_stt_model: str = "whisper-1"
    ruya_embedding_model: str = "BAAI/bge-m3"
    ruya_embedding_backend: str = "auto"  # auto | hash | bge-m3 | api
    ruya_ocr_enabled: bool = True
    ruya_ocr_lang: str = "ara+eng"
    ruya_tessdata_prefix: str = ""
    ruya_tesseract_cmd: str = ""
    ruya_poppler_path: str = ""
    ruya_corpus_root: str = ""
    redis_url: str = "redis://localhost:6379/0"
    next_public_api_base: str = "http://localhost:8000/api/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
