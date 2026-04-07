from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class TableSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", max_length=150)
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int = 0

    numeric_columns: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    dimensions: list[str] = Field(default_factory=list)
    date_columns: list[str] = Field(default_factory=list)

    preview: list[dict[str, Any]] = Field(default_factory=list)

    chart_ready: bool = False
    extraction_mode: str = Field(default="", max_length=100)
    confidence: float = 0.0

    @staticmethod
    def _clean_text_list(values: list[str], limit: int = 100) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()

        for value in values:
            text = str(value).strip()
            if not text:
                continue
            if text in seen:
                continue
            seen.add(text)
            cleaned.append(text[:100])

        return cleaned[:limit]

    @field_validator("columns")
    @classmethod
    def validate_columns(cls, value: list[str]) -> list[str]:
        return cls._clean_text_list(value)

    @field_validator("numeric_columns", "metrics", "dimensions", "date_columns")
    @classmethod
    def validate_column_groups(cls, value: list[str]) -> list[str]:
        return cls._clean_text_list(value)

    @field_validator("rows")
    @classmethod
    def validate_rows(cls, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        safe_rows: list[dict[str, Any]] = []

        for row in rows[:200]:
            if not isinstance(row, dict):
                continue

            safe_row: dict[str, Any] = {}
            for key, value in row.items():
                if not isinstance(key, str):
                    continue
                if isinstance(value, bytes):
                    continue
                if isinstance(value, (dict, list, set, tuple)):
                    continue
                safe_row[key] = value

            if safe_row:
                safe_rows.append(safe_row)

        return safe_rows

    @field_validator("preview")
    @classmethod
    def validate_preview(cls, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        safe_preview: list[dict[str, Any]] = []

        for row in rows[:10]:
            if not isinstance(row, dict):
                continue

            safe_row: dict[str, Any] = {}
            for key, value in row.items():
                if not isinstance(key, str):
                    continue
                if isinstance(value, bytes):
                    continue
                if isinstance(value, (dict, list, set, tuple)):
                    continue
                safe_row[key] = value

            if safe_row:
                safe_preview.append(safe_row)

        return safe_preview

    @field_validator("confidence")
    @classmethod
    def validate_confidence(cls, value: float) -> float:
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return 0.0

        if numeric < 0:
            return 0.0
        if numeric > 1:
            return 1.0
        return numeric

    @model_validator(mode="after")
    def finalize_table(self):
        if self.row_count <= 0:
            self.row_count = len(self.rows)

        if not self.preview and self.rows:
            self.preview = self.rows[:5]

        if self.columns:
            filtered_rows: list[dict[str, Any]] = []
            for row in self.rows:
                filtered_rows.append({k: v for k, v in row.items() if k in self.columns})
            self.rows = filtered_rows

            self.preview = [
                {k: v for k, v in row.items() if k in self.columns}
                for row in self.preview
            ]

        valid_columns = set(self.columns)

        if valid_columns:
            self.numeric_columns = [c for c in self.numeric_columns if c in valid_columns]
            self.metrics = [c for c in self.metrics if c in valid_columns]
            self.dimensions = [c for c in self.dimensions if c in valid_columns]
            self.date_columns = [c for c in self.date_columns if c in valid_columns]

        if not self.dimensions and self.columns:
            excluded = set(self.metrics) | set(self.date_columns) | set(self.numeric_columns)
            self.dimensions = [c for c in self.columns if c not in excluded]

        if not self.chart_ready:
            has_metric = bool(self.metrics)
            has_dimension = bool(self.dimensions or self.date_columns)
            enough_rows = self.row_count >= 2
            self.chart_ready = has_metric and has_dimension and enough_rows


        return self