"""Embedding client factory: hash stub | local bge-m3 | OpenAI-compatible API."""

from __future__ import annotations

from functools import lru_cache

from ru_ya.config import get_settings
from ru_ya.ingest.embed import EMBEDDING_DIM, EmbeddingClient, HashEmbeddingClient


class OpenAICompatibleEmbeddingClient(EmbeddingClient):
    """OpenAI-compatible /embeddings endpoint (OpenRouter or others)."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        dim: int = EMBEDDING_DIM,
        http_referer: str = "http://localhost:3000",
        app_title: str = "Ru-ya",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.dim = dim
        self.http_referer = http_referer
        self.app_title = app_title

    def embed(self, texts: list[str]) -> list[list[float]]:
        import json
        import urllib.request

        if not texts:
            return []
        # Batch conservatively
        vectors: list[list[float]] = []
        batch_size = 32
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            payload = json.dumps({"model": self.model, "input": batch}).encode()
            req = urllib.request.Request(
                f"{self.base_url}/embeddings",
                data=payload,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": self.http_referer,
                    "X-Title": self.app_title,
                },
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                body = json.loads(resp.read().decode())
            ordered = sorted(body["data"], key=lambda row: row["index"])
            for row in ordered:
                vec = list(row["embedding"])
                if len(vec) != self.dim:
                    # Allow non-1024 API models by padding/truncating to schema dim
                    if len(vec) < self.dim:
                        vec = vec + [0.0] * (self.dim - len(vec))
                    else:
                        vec = vec[: self.dim]
                vectors.append(vec)
        return vectors


class BgeM3EmbeddingClient(EmbeddingClient):
    """Local BAAI/bge-m3 via sentence-transformers (multilingual)."""

    def __init__(self, model_name: str = "BAAI/bge-m3") -> None:
        self.model_name = model_name
        self.dim = EMBEDDING_DIM
        self._model = None

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vectors = model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=len(texts) > 16,
        )
        return [list(map(float, row)) for row in vectors]


@lru_cache
def get_embedding_client() -> EmbeddingClient:
    settings = get_settings()
    backend = (getattr(settings, "ruya_embedding_backend", None) or "auto").lower()
    model = settings.ruya_embedding_model or "BAAI/bge-m3"

    if backend == "hash":
        return HashEmbeddingClient()

    if backend in {"openai", "openrouter", "api"}:
        if not settings.ruya_llm_api_key:
            return HashEmbeddingClient()
        return OpenAICompatibleEmbeddingClient(
            base_url=settings.ruya_llm_base_url,
            api_key=settings.ruya_llm_api_key,
            model=model if "/" in model and not model.startswith("BAAI/") else "openai/text-embedding-3-small",
            http_referer=settings.ruya_llm_http_referer,
            app_title=settings.ruya_llm_app_title,
        )

    if backend in {"bge-m3", "bge", "local"}:
        return BgeM3EmbeddingClient(model_name=model)

    # auto: prefer local bge-m3 if installed, else hash
    if backend == "auto":
        try:
            import sentence_transformers  # noqa: F401

            return BgeM3EmbeddingClient(model_name=model)
        except ImportError:
            return HashEmbeddingClient()

    return HashEmbeddingClient()
