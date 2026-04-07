from __future__ import annotations

from typing import Any

import pandas as pd

from app.schemas.table_schema import TableSpec


class DataFrameService:
    """Helpers to normalize extracted tables into pandas DataFrames."""

    def from_table_specs(self, tables: list[TableSpec]) -> dict[str, pd.DataFrame]:
        frames: dict[str, pd.DataFrame] = {}

        for index, table in enumerate(tables, start=1):
            name = table.name or f"table_{index}"
            rows = table.rows or table.preview or []

            if rows:
                frame = pd.DataFrame(rows)
                if table.columns:
                    ordered_columns = [col for col in table.columns if col in frame.columns]
                    remaining_columns = [col for col in frame.columns if col not in ordered_columns]
                    frame = frame[ordered_columns + remaining_columns]
            else:
                frame = pd.DataFrame(columns=table.columns)

            frames[name] = frame

        return frames

    @staticmethod
    def numeric_columns(frame: pd.DataFrame) -> list[str]:
        numeric_cols: list[str] = []

        for column in frame.columns:
            series = pd.to_numeric(frame[column], errors="coerce")
            non_null_ratio = series.notna().mean() if len(series) else 0
            if non_null_ratio >= 0.8 and series.notna().sum() > 0:
                numeric_cols.append(str(column))

        return numeric_cols

    @staticmethod
    def first_categorical_column(frame: pd.DataFrame, excluded: set[str]) -> str | None:
        best_column: str | None = None
        best_cardinality: int | None = None

        for column in frame.columns:
            name = str(column)
            if name in excluded:
                continue

            series = frame[column]
            if pd.api.types.is_numeric_dtype(series):
                continue

            unique_count = series.nunique(dropna=True)
            if unique_count == 0:
                continue

            if best_cardinality is None or unique_count < best_cardinality:
                best_cardinality = unique_count
                best_column = name

        return best_column

    @staticmethod
    def sample_rows(frame: pd.DataFrame, limit: int = 5) -> list[dict[str, Any]]:
        if frame.empty or limit <= 0:
            return []
        return frame.head(limit).where(frame.notna(), None).to_dict(orient="records")

    @staticmethod
    def to_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
        return frame.where(frame.notna(), None).to_dict(orient="records")