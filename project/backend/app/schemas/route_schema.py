from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


RouteType = Literal[
    "chat",
    "rag_only",
    "analysis_only",
    "chart_only",
    "report_only",
    "hybrid",
    "download_report",
]

ResponseMode = Literal[
    "text",
    "structured",
    "chart_only",
    "report_only",
    "report_with_chart",
    "file_ready",
]

StepType = Literal[
    "router",
    "rag",
    "analysis",
    "chart",
    "report",
    "formatter",
    "chat",
]


class RouteRequest(BaseModel):
    query: str = Field(..., min_length=1)
    document_id: str | None = None


class RouteNeeds(BaseModel):
    retrieval: bool = False
    analysis: bool = False
    chart: bool = False
    report: bool = False
    download: bool = False


class RouteResponse(BaseModel):
    route: RouteType
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)

    requires_document: bool = False
    response_mode: ResponseMode = "text"

    needs_rag: bool = False
    needs_analysis: bool = False
    needs_chart: bool = False
    needs_report: bool = False
    needs_download: bool = False
    needs: RouteNeeds | None = None

    steps: list[StepType] = Field(default_factory=list)
    reason: str = Field(default="Route selected by router.", min_length=1)
