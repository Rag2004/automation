from __future__ import annotations

import io
import logging
import re
from pathlib import Path
from typing import List, Optional, Tuple

from googleapiclient.discovery import Resource
from googleapiclient.http import MediaIoBaseDownload

from .utils import extract_drive_file_id


logger = logging.getLogger(__name__)


class DriveDownloader:
    """Downloads media files from Google Drive into a temporary directory."""

    def __init__(self, drive_service: Resource, temp_dir: Path) -> None:
        self._service = drive_service
        self._temp_dir = temp_dir
        self._temp_dir.mkdir(parents=True, exist_ok=True)

    def _download_file_by_id(
        self, file_id: str, name_prefix: str, sr_no: str | int
    ) -> Optional[Tuple[Path, str]]:
        """Download a single Drive file by ID."""
        try:
            meta = (
                self._service.files()
                .get(fileId=file_id, fields="id,name,mimeType")
                .execute()
            )
            name = meta.get("name", f"media_{file_id}")
            mime_type = meta.get("mimeType", "application/octet-stream")
            logger.info(
                "Downloading media for row %s: %s (%s)", sr_no, name, mime_type
            )

            request = self._service.files().get_media(fileId=file_id)
            fh = io.BytesIO()
            downloader = MediaIoBaseDownload(fh, request)

            done = False
            while not done:
                status, done = downloader.next_chunk()
                if status:
                    logger.debug("Download progress: %.1f%%", status.progress() * 100)

            fh.seek(0)

            safe_name = f"{sr_no}_{name_prefix}_{name}"
            dest_path = self._temp_dir / safe_name
            with open(dest_path, "wb") as out:
                out.write(fh.read())

            if not (mime_type.startswith("image/") or mime_type.startswith("video/")):
                logger.warning(
                    "Unsupported media type %s for row %s. File saved at %s but will be skipped.",
                    mime_type,
                    sr_no,
                    dest_path,
                )
                return None

            return dest_path, mime_type
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to download media for row %s: %s", sr_no, exc)
            return None

    def download_media_from_link(
        self, link: str, sr_no: str | int
    ) -> List[Tuple[Path, str]]:
        """
        Download media from a Google Drive sharing link.

        Supports:
            - Direct file links.
            - Folder links (downloads up to the first 10 image/video files).

        Returns a list of (path, mime_type). If the link is invalid or yields no
        supported media, an empty list is returned.
        """
        if not link:
            logger.warning("No media link provided for row %s; skipping.", sr_no)
            return []

        # Detect folder links: /folders/<FOLDER_ID>
        folder_match = re.search(r"/folders/([a-zA-Z0-9_-]+)", link)
        if folder_match:
            folder_id = folder_match.group(1)
            logger.info("Detected Drive folder link for row %s.", sr_no)
            try:
                query = (
                    f"'{folder_id}' in parents and "
                    "(mimeType contains 'image/' or mimeType contains 'video/')"
                )
                result = (
                    self._service.files()
                    .list(
                        q=query,
                        fields="files(id,name,mimeType)",
                        orderBy="name",
                        pageSize=10,
                    )
                    .execute()
                )
                files = result.get("files", [])
                if not files:
                    logger.warning(
                        "No image/video files found in folder for row %s.", sr_no
                    )
                    return []

                downloaded: List[Tuple[Path, str]] = []
                for idx, file_meta in enumerate(files, start=1):
                    file_id = file_meta.get("id")
                    if not file_id:
                        continue
                    media = self._download_file_by_id(file_id, f"{idx}", sr_no)
                    if media:
                        downloaded.append(media)

                return downloaded
            except Exception as exc:  # noqa: BLE001
                logger.error("Failed to list/download folder media for row %s: %s", sr_no, exc)
                return []

        # Otherwise, treat as a file link (possibly mixed with other URLs/text).
        candidates = []
        for token in re.split(r"[\s,]+", link):
            if "drive.google.com" in token:
                candidates.append(token)
        if not candidates and "drive.google.com" in link:
            candidates.append(link)

        file_id = None
        for candidate in candidates:
            file_id = extract_drive_file_id(candidate)
            if file_id:
                break

        if not file_id:
            logger.warning("Could not parse Drive file ID from link for row %s.", sr_no)
            return []

        media = self._download_file_by_id(file_id, "1", sr_no)
        return [media] if media else []

    def cleanup_file(self, path: Path) -> None:
        """Delete a downloaded file; errors are logged but ignored."""
        try:
            if path.exists():
                path.unlink()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed to remove temp file %s: %s", path, exc)


