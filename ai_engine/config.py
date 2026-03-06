from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# Project root = parent of ai_engine package (where .env and main.py live)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENV_PATH = _PROJECT_ROOT / ".env"


@dataclass
class AppConfig:
    """Application configuration for the AI Content Intelligence Engine."""

    gemini_api_key: str
    google_credentials_path: Path
    sheet_id: str
    sheet_range: str
    temp_dir: Path
    default_brand: str = "luxury_interiors"
    gemini_models: Optional[str] = None  # Comma-separated; if set, use these instead of default fallback list
    gemini_delay_between_rows_seconds: int = 0  # Optional delay before each row's Gemini call (use 90–120 if strict RPM)
    use_openai_vision: bool = False  # If True and openai_api_key set, use OpenAI (gpt-4o-mini) instead of Gemini
    openai_api_key: Optional[str] = None
    use_huggingface_vision: bool = False  # If True and huggingface_token set, use HF Inference API (free, no card)
    huggingface_token: Optional[str] = None

    @property
    def temp_dir_str(self) -> str:
        """Return temp directory as a string path."""
        return str(self.temp_dir)


def _get_env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.getenv(name)
    if value is not None and value.strip():
        return value.strip()
    return default


def load_config() -> AppConfig:
    """
    Load application configuration from environment variables (preferred) with
    sensible defaults that can be edited for local development.

    Environment variables:
        GEMINI_API_KEY: Gemini API key from Google AI Studio.
        GOOGLE_SERVICE_ACCOUNT_FILE: Absolute path to service account JSON.
        SHEET_ID: Google Sheet ID (the long ID between `/d/` and `/edit`).
        SHEET_RANGE: A1 range for data rows, e.g. `demo!A2:I`.
        TEMP_DIR: Directory for temporary media downloads.
        DEFAULT_BRAND: Optional brand key used by the prompt builder.

    Sheet connection:
        - Open your Google Sheet in the browser.
        - Copy the long ID between `/d/` and `/edit` in the URL.
        - Use the bottom tab name (e.g. `demo`) plus column range `A2:I`
          to form `SHEET_RANGE`, for example: `demo!A2:I`.
    """

    # Load .env from project root so it's found regardless of current working directory.
    load_dotenv(_ENV_PATH)

    gemini_api_key = _get_env("GEMINI_API_KEY", "")
    google_credentials = _get_env("GOOGLE_SERVICE_ACCOUNT_FILE", "")
    sheet_id = _get_env("SHEET_ID", "")
    sheet_range = _get_env("SHEET_RANGE", "demo!A2:I")
    temp_dir = _get_env("TEMP_DIR", "./temp")
    default_brand = _get_env("DEFAULT_BRAND", "luxury_interiors")
    raw_models = _get_env("GEMINI_MODELS")
    # Avoid accidentally using "GEMINI_MODELS=gemini-..." as the model name if .env was mis-edited
    if raw_models and raw_models.upper().startswith("GEMINI_MODELS="):
        raw_models = raw_models.split("=", 1)[-1].strip()
    gemini_models = raw_models if (raw_models and raw_models.strip()) else None
    delay_str = _get_env("GEMINI_DELAY_BETWEEN_ROWS", "0")
    try:
        gemini_delay_between_rows_seconds = max(0, int(delay_str))
    except ValueError:
        gemini_delay_between_rows_seconds = 0

    use_openai_vision = _get_env("USE_OPENAI_VISION", "").strip().lower() in ("1", "true", "yes")
    openai_api_key = _get_env("OPENAI_API_KEY")
    use_huggingface_vision = _get_env("USE_HUGGINGFACE_VISION", "").strip().lower() in ("1", "true", "yes")
    huggingface_token = _get_env("HUGGINGFACE_TOKEN")

    if not use_huggingface_vision and not use_openai_vision and not gemini_api_key:
        raise RuntimeError(
            "Set GEMINI_API_KEY, or USE_OPENAI_VISION=1 and OPENAI_API_KEY, or USE_HUGGINGFACE_VISION=1 and HUGGINGFACE_TOKEN (free)."
        )
    if use_openai_vision and not openai_api_key:
        raise RuntimeError("USE_OPENAI_VISION=1 but OPENAI_API_KEY is not set. Get a key at https://platform.openai.com/api-keys")
    if use_huggingface_vision and not huggingface_token:
        raise RuntimeError(
            "USE_HUGGINGFACE_VISION=1 but HUGGINGFACE_TOKEN is not set. "
            "Free token at https://huggingface.co/settings/tokens (create a Read token)."
        )

    if not google_credentials:
        raise RuntimeError(
            "GOOGLE_SERVICE_ACCOUNT_FILE is not set. "
            "Provide the absolute path to your service account JSON file."
        )

    if not sheet_id:
        raise RuntimeError(
            "SHEET_ID is not set. "
            "Use the long ID between `/d/` and `/edit` in your Google Sheet URL."
        )

    config = AppConfig(
        gemini_api_key=gemini_api_key,
        google_credentials_path=Path(google_credentials),
        sheet_id=sheet_id,
        sheet_range=sheet_range,
        temp_dir=Path(temp_dir),
        default_brand=default_brand,
        gemini_models=gemini_models,
        gemini_delay_between_rows_seconds=gemini_delay_between_rows_seconds,
        use_openai_vision=use_openai_vision,
        openai_api_key=openai_api_key,
        use_huggingface_vision=use_huggingface_vision,
        huggingface_token=huggingface_token,
    )

    return config


