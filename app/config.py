"""Single job: load configuration from environment variables (.env in dev).

No secrets are hardcoded here. Values are read once at Settings() construction
time so the rest of the app never touches os.environ directly.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    env_path = _REPO_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path)


@dataclass(frozen=True)
class Settings:
    stock_api_url: str
    reporting_db_dir: Path
    draft_quotes_path: Path
    output_path: Path
    processing_time: str | None  # ISO 8601 string or None -> use real clock
    stock_api_timeout_seconds: float
    stock_api_max_retries: int
    stock_api_backoff_base_seconds: float
    app_db_path: Path

    @staticmethod
    def load() -> "Settings":
        _load_env()
        data_pack = _REPO_ROOT / "data-pack_platform"
        return Settings(
            stock_api_url=os.environ.get("STOCK_API_URL", "http://localhost:8080"),
            reporting_db_dir=Path(
                os.environ.get("REPORTING_DB_DIR", str(data_pack / "reporting_db"))
            ),
            draft_quotes_path=Path(
                os.environ.get(
                    "DRAFT_QUOTES_PATH", str(data_pack / "draft_quotes.json")
                )
            ),
            output_path=Path(
                os.environ.get("OUTPUT_PATH", str(_REPO_ROOT / "outputs" / "routing_results.json"))
            ),
            processing_time=os.environ.get("PROCESSING_TIME") or None,
            stock_api_timeout_seconds=float(
                os.environ.get("STOCK_API_TIMEOUT_SECONDS", "2.0")
            ),
            stock_api_max_retries=int(os.environ.get("STOCK_API_MAX_RETRIES", "3")),
            stock_api_backoff_base_seconds=float(
                os.environ.get("STOCK_API_BACKOFF_BASE_SECONDS", "0.2")
            ),
            app_db_path=Path(
                os.environ.get("APP_DB_PATH", str(_REPO_ROOT / "outputs" / "app.db"))
            ),
        )
