from __future__ import annotations

import logging
from typing import List, Tuple

from googleapiclient.discovery import Resource

from .config import AppConfig
from .utils import ContentDescription


logger = logging.getLogger(__name__)


def _a1_for_cell(column_letter: str, row_index: int, sheet_name: str) -> str:
    return f"{sheet_name}!{column_letter}{row_index}"


class SheetWriter:
    """Writes strategy and status updates back to the Google Sheet."""

    def __init__(self, sheets_service: Resource, config: AppConfig) -> None:
        self._service = sheets_service
        self._config = config

        # Extract sheet name from range like "demo!A2:I"
        if "!" in self._config.sheet_range:
            self._sheet_name = self._config.sheet_range.split("!", 1)[0]
        else:
            self._sheet_name = self._config.sheet_range

    def update_row_description(self, row_index: int, content: ContentDescription) -> None:
        """Write the visual description and mark the row as Done."""
        strategy_cell = _a1_for_cell("H", row_index, self._sheet_name)
        status_cell = _a1_for_cell("I", row_index, self._sheet_name)

        body = {"values": [[content.to_markdown()]]}
        logger.info("Updating strategy in cell %s", strategy_cell)
        self._service.spreadsheets().values().update(
            spreadsheetId=self._config.sheet_id,
            range=strategy_cell,
            valueInputOption="RAW",
            body=body,
        ).execute()

        logger.info("Marking status Done in cell %s", status_cell)
        status_body = {"values": [["Done"]]}
        self._service.spreadsheets().values().update(
            spreadsheetId=self._config.sheet_id,
            range=status_cell,
            valueInputOption="RAW",
            body=status_body,
        ).execute()

    def batch_update_rows(self, updates: List[Tuple[int, ContentDescription]]) -> None:
        """Optional batch update to reduce API calls."""
        if not updates:
            return

        data = []
        for row_index, content in updates:
            strategy_cell = _a1_for_cell("H", row_index, self._sheet_name)
            status_cell = _a1_for_cell("I", row_index, self._sheet_name)
            data.append(
                {
                    "range": strategy_cell,
                    "values": [[content.to_markdown()]],
                }
            )
            data.append(
                {
                    "range": status_cell,
                    "values": [["Done"]],
                }
            )

        logger.info("Batch updating %d cells in sheet.", len(data))
        body = {"valueInputOption": "RAW", "data": data}
        self._service.spreadsheets().values().batchUpdate(
            spreadsheetId=self._config.sheet_id,
            body=body,
        ).execute()


