from __future__ import annotations

import functools
import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, TypeVar

from google.oauth2.service_account import Credentials


LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def setup_logging(level: int = logging.INFO) -> None:
    """Configure root logging for the engine."""
    logging.basicConfig(level=level, format=LOG_FORMAT)


def ensure_temp_dir(path: Path) -> Path:
    """Ensure that the given temp directory exists."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_service_account_credentials(
    google_credentials_path: Path, scopes: Iterable[str]
) -> Credentials:
    """
    Load service account credentials for the given scopes.

    The file is expected to be a standard Google Cloud service account JSON key.
    """
    if not google_credentials_path.exists():
        raise FileNotFoundError(
            f"Google service account file not found at: {google_credentials_path}"
        )
    return Credentials.from_service_account_file(str(google_credentials_path), scopes=list(scopes))


def extract_drive_file_id(url: str) -> Optional[str]:
    """
    Extract a Google Drive file ID from common sharing URL formats.

    Supported patterns:
        - https://drive.google.com/file/d/<FILE_ID>/view
        - https://drive.google.com/open?id=<FILE_ID>
        - https://drive.google.com/uc?id=<FILE_ID>&export=download
    """
    if not url:
        return None

    # /file/d/<id>/ or /file/d/<id>
    m = re.search(r"/file/d/([a-zA-Z0-9_-]+)", url)
    if m:
        return m.group(1)

    # open?id=<id> or uc?id=<id>
    m = re.search(r"[?&]id=([a-zA-Z0-9_-]+)", url)
    if m:
        return m.group(1)

    return None


F = TypeVar("F", bound=Callable[..., Any])


def retry_with_backoff(
    max_retries: int = 3, base_delay: float = 1.0, exceptions: tuple[type[BaseException], ...] = (Exception,)
) -> Callable[[F], F]:
    """
    Simple exponential backoff retry decorator.

    Usage:
        @retry_with_backoff(max_retries=3)
        def call_external_api(...):
            ...
    """

    def decorator(func: F) -> F:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            attempt = 0
            while True:
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:  # type: ignore[misc]
                    attempt += 1
                    if attempt > max_retries:
                        logging.getLogger(func.__module__).error(
                            "Function %s failed after %s retries: %s",
                            func.__name__,
                            max_retries,
                            exc,
                        )
                        raise
                    sleep_for = base_delay * (2 ** (attempt - 1))
                    logging.getLogger(func.__module__).warning(
                        "Error in %s (attempt %s/%s): %s. Retrying in %.1fs...",
                        func.__name__,
                        attempt,
                        max_retries,
                        exc,
                        sleep_for,
                    )
                    time.sleep(sleep_for)

        return wrapper  # type: ignore[return-value]

    return decorator


@dataclass
class ContentRow:
    sheet_row_index: int
    sr_no: str
    title: str
    format: str
    reference: str
    final_link: str
    cover_photo: str
    description: str
    status: str


@dataclass
class ContentDescription:
    """Plain visual description of the media content."""

    description: str

    def to_markdown(self) -> str:
        return self.description.strip()


