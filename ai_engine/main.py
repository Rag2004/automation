from __future__ import annotations

import logging
import os
import time

import google.genai as genai
from googleapiclient.discovery import build

from .config import load_config
from .drive_downloader import DriveDownloader
from .prompt_builder import PromptBuilder
from .sheet_reader import SheetReader
from .sheet_writer import SheetWriter
from .utils import ensure_temp_dir, get_service_account_credentials, setup_logging
from .vision_analyzer import GeminiDescriptionModel, OpenAIDescriptionModel, HuggingFaceDescriptionModel


logger = logging.getLogger(__name__)

GEMINI_QUOTA_MSG = (
    "Gemini API returned 429 (quota or rate limit). "
    "If you use a paid key: wait 1 minute and try again (RPM limit). "
    "If free tier: create a NEW key at https://aistudio.google.com/apikey → "
    "Create API key → **Create API key in new project**. "
    "Put the key in .env as GEMINI_API_KEY and run from the project folder."
)


def _check_gemini_quota(api_key: str) -> bool:
    """One minimal call; return True if quota available, False if 429. Retries once after 65s on 429 (RPM)."""
    if os.getenv("SKIP_GEMINI_CHECK", "").strip().lower() in ("1", "true", "yes"):
        logger.info("Startup Gemini check skipped (SKIP_GEMINI_CHECK=1).")
        return True
    for attempt in range(2):
        try:
            client = genai.Client(api_key=api_key)
            client.models.generate_content(model="gemini-2.0-flash-lite", contents="Say OK")
            logger.info("Gemini API key OK (quota available).")
            return True
        except Exception as e:  # noqa: BLE001
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e) or "quota" in str(e).lower():
                if attempt == 0:
                    logger.warning("429 on startup check. Waiting 65 seconds then retrying once (rate limit?)...")
                    time.sleep(65)
                    continue
                return False
            logger.warning("Gemini check failed (non-quota): %s. Continuing anyway.", e)
            return True
    return False


def main() -> None:
    setup_logging()
    logger.info("Starting AI Content Intelligence Engine")

    config = load_config()
    if config.use_huggingface_vision:
        logger.info("Using Hugging Face Vision (free tier, no card).")
    elif config.use_openai_vision:
        logger.info("Using OpenAI Vision (gpt-4o-mini) instead of Gemini.")
    else:
        key_tail = config.gemini_api_key[-4:] if len(config.gemini_api_key) >= 4 else "****"
        logger.info("Using GEMINI_API_KEY ending in ...%s", key_tail)
        if not _check_gemini_quota(config.gemini_api_key):
            logger.error(GEMINI_QUOTA_MSG)
            raise SystemExit(1)

    ensure_temp_dir(config.temp_dir)

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    credentials = get_service_account_credentials(config.google_credentials_path, scopes)

    sheets_service = build("sheets", "v4", credentials=credentials)
    drive_service = build("drive", "v3", credentials=credentials)

    sheet_reader = SheetReader(sheets_service, config)
    sheet_writer = SheetWriter(sheets_service, config)
    drive_downloader = DriveDownloader(drive_service, config.temp_dir)

    prompt_builder = PromptBuilder()
    if config.use_huggingface_vision:
        description_model = HuggingFaceDescriptionModel(config=config)
    elif config.use_openai_vision:
        description_model = OpenAIDescriptionModel(config=config)
    else:
        description_model = GeminiDescriptionModel(config=config)

    pending_rows = sheet_reader.get_pending_rows()
    if not pending_rows:
        logger.info("No pending rows found. Nothing to do.")
        return

    logger.info("Processing %d pending rows.", len(pending_rows))
    if config.gemini_delay_between_rows_seconds > 0:
        logger.info(
            "GEMINI_DELAY_BETWEEN_ROWS=%ds: waiting before each row's Gemini call.",
            config.gemini_delay_between_rows_seconds,
        )

    for i, row in enumerate(pending_rows):
        media_paths = []
        logger.info("Processing row %s - %s", row.sr_no, row.title)
        try:
            # Optional delay before this row's Gemini call (helps with strict RPM limits)
            if config.gemini_delay_between_rows_seconds > 0 and i > 0:
                logger.info("Waiting %d seconds before Gemini call (rate limit)...", config.gemini_delay_between_rows_seconds)
                time.sleep(config.gemini_delay_between_rows_seconds)

            link = row.final_link or row.cover_photo
            media_items = drive_downloader.download_media_from_link(link, row.sr_no)
            if not media_items:
                logger.warning("Skipping row %s due to missing or invalid media.", row.sr_no)
                continue

            media_paths = [p for (p, _mt) in media_items]
            mime_types = [mt for (_p, mt) in media_items]
            has_video = any(mt.startswith("video/") for mt in mime_types)

            prompt = prompt_builder.build_prompt(
                row, file_count=len(media_paths), has_video=has_video
            )
            result = description_model.describe(media_paths, prompt)

            sheet_writer.update_row_description(row.sheet_row_index, result)
            logger.info("Row %s updated successfully.", row.sr_no)
        except RuntimeError as exc:  # noqa: BLE001
            if "quota" in str(exc).lower() or "429" in str(exc):
                logger.warning(
                    "Row %s skipped: Gemini quota/rate limit. Row left as Pending. "
                    "Use a new API key (new project) or run again later.",
                    row.sr_no,
                )
            else:
                raise
        except Exception as exc:  # noqa: BLE001
            logger.error("Error processing row %s: %s", row.sr_no, exc)
        finally:
            for p in media_paths:
                drive_downloader.cleanup_file(p)

    logger.info("Processing complete.")


if __name__ == "__main__":
    main()
