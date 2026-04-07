from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.chart_schema import ChartSpec
from app.schemas.report_schema import ReportSpec
from app.schemas.table_schema import TableSpec


class APIResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success", "partial", "failed"] = "success"
    content: str = ""

    report: ReportSpec | None = None
    charts: list[ChartSpec] = Field(default_factory=list)
    tables: list[TableSpec] = Field(default_factory=list)

    sources: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    document_id: str | None = None

    # Frontend download signal + metadata
    # Backend no longer generates PDF files.
    download_ready: bool = False
    download_url: str | None = None
    file_url: str | None = None
    file_name: str | None = None
    file_type: str | None = None

    @field_validator("content")
    @classmethod
    def validate_content_is_human_readable(cls, value: str) -> str:
        stripped = str(value or "").strip()
        if not stripped:
            return ""

        if len(stripped) > 1500:
            stripped = stripped[:1500].rstrip() + "..."

        if stripped.startswith("```") and stripped.endswith("```"):
            lines = stripped.splitlines()
            if len(lines) >= 3:
                stripped = "\n".join(lines[1:-1]).strip()

        try:
            parsed: Any = json.loads(stripped)
        except json.JSONDecodeError:
            return stripped

        structured_keys = {
            "chart",
            "charts",
            "chart_type",
            "series",
            "x_axis",
            "labels",
            "rows",
            "tables",
            "columns",
            "report",
            "title",
            "summary",
            "insights",
            "recommendations",
            "conclusion",
            "download_url",
            "file_url",
            "download_ready",
            "file_name",
            "file_type",
        }

        if isinstance(parsed, dict):
            matched_keys = structured_keys.intersection(parsed.keys())
            if len(matched_keys) >= 2:
                raise ValueError("Structured payloads must not be embedded in content.")

        if isinstance(parsed, list):
            raise ValueError("Array-like payloads must not be embedded in content.")

        return stripped

    @field_validator("sources")
    @classmethod
    def validate_sources(cls, value: list[str]) -> list[str]:
        compressed_pattern = re.compile(r"^[A-Za-z0-9+/=]{180,}$")
        safe: list[str] = []

        for item in value:
            text = str(item).strip()
            if not text:
                continue
            if len(text) > 600:
                continue
            if compressed_pattern.match(text):
                continue
            safe.append(text)

        return safe[:20]

    @field_validator("warnings")
    @classmethod
    def validate_warnings(cls, value: list[str]) -> list[str]:
        return [str(v).strip()[:300] for v in value if str(v).strip()][:10]

    @field_validator("download_url", "file_url", "file_name", "file_type")
    @classmethod
    def validate_optional_text_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @model_validator(mode="after")
    def validate_not_fully_empty(self):
        has_content = bool(self.content.strip())
        has_report = self.report is not None
        has_charts = len(self.charts) > 0
        has_tables = len(self.tables) > 0
        has_download = bool(self.download_ready)

        if not any([has_content, has_report, has_charts, has_tables, has_download]):
            raise ValueError("APIResponse must contain at least one meaningful output field.")

        if self.status == "failed" and any([has_report, has_charts, has_tables, has_download]):
            self.status = "partial"

        if self.download_ready:
            if not self.file_name:
                self.file_name = "report.pdf"
            if not self.file_type:
                self.file_type = "application/pdf"

        return self