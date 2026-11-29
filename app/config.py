import os
from pathlib import Path
from dotenv import load_dotenv

# Resolve logpulse_ai/ root directory reliably across Windows & Linux/Docker
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """12-Factor App Singleton configuration for LogPulse AI."""

    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    CHAT_MODELS: list[str] = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]
    EMBED_MODEL: str = "gemini-embedding-001"

    # Persistent local storage paths (SQLite OLTP + ChromaDB HNSW)
    DATA_DIR: Path = BASE_DIR / "data"
    SQLITE_DB_PATH: Path = DATA_DIR / "logpulse.db"
    CHROMA_DIR: Path = BASE_DIR / "chroma_db"

    # Tier-1 Deterministic Triage Thresholds
    LATENCY_THRESHOLD_MS: float = 800.0
    ERROR_SPIKE_WINDOW_SECONDS: int = 60
    ERROR_SPIKE_MAX_COUNT: int = 3


settings = Settings()
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)