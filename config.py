from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent


def _project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


@dataclass(frozen=True)
class Settings:
    ollama_model: str
    ollama_base_url: str
    telegram_bot_token: str
    telegram_channel_id: str
    telegram_test_channel_id: str
    database_path: Path
    default_post_language: str
    drafts_dir: Path
    image_dir: Path
    candidate_limit: int = 24
    recent_post_days: int = 45
    similarity_threshold: float = 0.78

    def telegram_channel(self, test: bool = False) -> str:
        return self.telegram_test_channel_id if test else self.telegram_channel_id


def load_settings(env_file: str | Path | None = None) -> Settings:
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)
    return Settings(
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen3.6:latest").strip(),
        ollama_base_url=os.getenv(
            "OLLAMA_BASE_URL", "http://localhost:11434"
        ).rstrip("/"),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_channel_id=os.getenv("TELEGRAM_CHANNEL_ID", "").strip(),
        telegram_test_channel_id=os.getenv("TELEGRAM_TEST_CHANNEL_ID", "").strip(),
        database_path=_project_path(
            os.getenv("DATABASE_PATH", "data/ai_with_mahdi.db")
        ),
        default_post_language=os.getenv("DEFAULT_POST_LANGUAGE", "fa").strip(),
        drafts_dir=_project_path(os.getenv("DRAFTS_DIR", "drafts")),
        image_dir=_project_path(os.getenv("IMAGE_DIR", "drafts/images")),
        candidate_limit=int(os.getenv("CANDIDATE_LIMIT", "24")),
        recent_post_days=int(os.getenv("RECENT_POST_DAYS", "45")),
        similarity_threshold=float(os.getenv("SIMILARITY_THRESHOLD", "0.78")),
    )
