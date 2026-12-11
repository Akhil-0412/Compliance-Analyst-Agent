"""Runtime settings, read once from the environment (and backend/.env if present)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

_PLACEHOLDER_MARKERS = ("your_", "your-", "dummy", "changeme", "replace", "xxxx", "<", "placeholder")


def secret(name: str) -> str | None:
    """Returns an API key from the environment, ignoring empty and placeholder values."""
    value = (os.getenv(name) or "").strip()
    if len(value) < 12 or any(marker in value.lower() for marker in _PLACEHOLDER_MARKERS):
        return None
    return value


def env_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name)
    if not raw:
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    corpus_dir: Path
    cache_dir: Path
    allowed_origins: list[str]
    api_key: str | None
    rate_limit_per_minute: int
    max_query_chars: int
    dense_retrieval: bool
    embedding_model: str
    max_analysis_attempts: int
    review_confidence_threshold: float
    thread_ttl_seconds: int
    tavily_api_key: str | None


settings = Settings(
    corpus_dir=BACKEND_DIR / "data" / "corpus",
    cache_dir=Path(os.getenv("CACHE_DIR", BACKEND_DIR / "data" / "cache")),
    allowed_origins=env_list("ALLOWED_ORIGINS", ["http://localhost:3000", "http://127.0.0.1:3000"]),
    api_key=secret("API_KEY"),
    rate_limit_per_minute=env_int("RATE_LIMIT_PER_MINUTE", 20),
    max_query_chars=env_int("MAX_QUERY_CHARS", 4000),
    dense_retrieval=env_bool("DENSE_RETRIEVAL", True),
    embedding_model=os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
    max_analysis_attempts=env_int("MAX_ANALYSIS_ATTEMPTS", 3),
    review_confidence_threshold=float(os.getenv("REVIEW_CONFIDENCE_THRESHOLD", "0.7")),
    thread_ttl_seconds=env_int("THREAD_TTL_SECONDS", 1800),
    tavily_api_key=secret("TAVILY_API_KEY"),
)
