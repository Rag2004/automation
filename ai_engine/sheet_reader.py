from __future__ import annotations

import logging
from typing import List

from googleapiclient.discovery import Resource

from .config import AppConfig
from .utils import ContentRow


logger = logging.getLogger(__name__)


class SheetReader:
    """Reads content rows from a Google Sheet and exposes pending items."""

    def __init__(self, sheets_service: Resource, config: AppConfig) -> None:
        self._service = sheets_service
        self._config = config

    def get_pending_rows(self) -> List[ContentRow]:
        """
        Return all rows where Status == 'Pending' (case-insensitive).

        The configured `sheet_range` is expected to start at the first data row
        (e.g. `demo!A2:I`). The absolute sheet row index is derived from the
        starting row of the range plus the local row offset.
        """
        logger.info("Fetching rows from sheet range %s", self._config.sheet_range)

        result = (
            self._service.spreadsheets()
            .values()
            .get(spreadsheetId=self._config.sheet_id, range=self._config.sheet_range)
            .execute()
        )
        values = result.get("values", [])

        if not values:
            logger.info("No data found in the configured sheet range.")
            return []

        # Determine starting row from range like "demo!A2:I"
        range_part = self._config.sheet_range.split("!", 1)[-1]
        # Take the starting row number from the leftmost cell reference (e.g. A2)
        start_row_str = "".join(ch for ch in range_part.split(":", 1)[0] if ch.isdigit())
        start_row = int(start_row_str) if start_row_str else 2

        pending_rows: List[ContentRow] = []

        for idx, row in enumerate(values):
            # Normalize to 9 columns
            normalized = (row + [""] * 9)[:9]
            (
                sr_no,
                title,
                content_format,
                reference,
                final_link,
                cover_photo,
                description,
                _ai_strategy,
                status,
            ) = normalized

            status_normalized = (status or "").strip().lower()
            if status_normalized != "pending":
                continue

            sheet_row_index = start_row + idx
            pending_rows.append(
                ContentRow(
                    sheet_row_index=sheet_row_index,
                    sr_no=str(sr_no),
                    title=title or "",
                    format=content_format or "",
                    reference=reference or "",
                    final_link=final_link or "",
                    cover_photo=cover_photo or "",
                    description=description or "",
                    status=status or "",
                )
            )

        logger.info("Found %d pending rows.", len(pending_rows))
        return pending_rows


