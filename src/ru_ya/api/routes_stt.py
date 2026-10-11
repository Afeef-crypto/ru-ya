"""Speech-to-text via OpenAI-compatible /audio/transcriptions (Whisper)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from ru_ya.config import get_settings

router = APIRouter(prefix="/stt", tags=["stt"])


def _resolve_stt_credentials() -> tuple[str, str, str] | None:
    """Return (base_url, api_key, model) or None if Whisper STT is not usable."""
    settings = get_settings()
    stt_key = (settings.ruya_stt_api_key or "").strip()
    llm_key = (settings.ruya_llm_api_key or "").strip()
    base = (settings.ruya_stt_base_url or "https://api.openai.com/v1").rstrip("/")
    model = settings.ruya_stt_model or "whisper-1"

    # Prefer dedicated STT key.
    if stt_key:
        return base, stt_key, model

    # Never send OpenRouter chat keys to OpenAI/Groq Whisper — they are rejected.
    if llm_key.startswith("sk-or-"):
        return None

    # Allow non-OpenRouter LLM keys only when STT base is not OpenRouter.
    if llm_key and "openrouter.ai" not in base:
        return base, llm_key, model
    return None


@router.get("/status")
def stt_status():
    creds = _resolve_stt_credentials()
    return {
        "available": creds is not None,
        "provider": (creds[0] if creds else None),
        "hint": (
            None
            if creds
            else "Set RUYA_STT_API_KEY for Whisper (OpenAI or Groq). OpenRouter chat keys cannot transcribe audio."
        ),
    }


@router.post("")
async def transcribe_audio(
    file: UploadFile = File(...),
    language: str = Form("en"),
):
    creds = _resolve_stt_credentials()
    if creds is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Whisper STT is not configured. Set RUYA_STT_API_KEY "
                "(OpenAI or Groq). An OpenRouter key cannot be used for audio."
            ),
        )
    base, api_key, model = creds

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio")

    boundary = "----RuyaSttBoundary7MA4YWxkTrZu0gW"
    filename = file.filename or "speech.webm"
    content_type = file.content_type or "audio/webm"
    lang = "ar" if language.lower().startswith("ar") else "en"
    settings = get_settings()

    body = b""
    for name, value in (
        ("model", model.encode()),
        ("language", lang.encode()),
        ("response_format", b"json"),
    ):
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        body += value + b"\r\n"
    body += f"--{boundary}\r\n".encode()
    body += (
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode()
    body += data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()

    req = urllib.request.Request(
        f"{base}/audio/transcriptions",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "HTTP-Referer": settings.ruya_llm_http_referer,
            "X-Title": settings.ruya_llm_app_title,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:240]
        raise HTTPException(
            status_code=502,
            detail="Speech provider rejected the request. Check RUYA_STT_API_KEY / RUYA_STT_BASE_URL.",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"STT failed: {exc}") from exc

    text = (payload.get("text") or "").strip()
    return {"text": text, "language": lang}
