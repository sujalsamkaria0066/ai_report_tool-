from typing import Any

from pydantic import BaseModel, Field

from app.schemas.chart_schema import ChartSpec
from app.schemas.report_schema import ReportSpec
from app.schemas.route_schema import RouteResponse, RouteType, StepType
from app.schemas.table_schema import TableSpec


class GraphState(BaseModel):
    model_config = {
        "arbitrary_types_allowed": True
    }

    user_query: str = ""
    document_id: str | None = None
    route: RouteType | None = None

    router_output: RouteResponse | dict[str, Any] | None = None
    rag_output: dict[str, Any] | str = Field(default_factory=dict)
    analysis_output: dict[str, Any] = Field(default_factory=dict)
    chat_output: str | dict[str, Any] = ""
    chart_output: list[ChartSpec] = Field(default_factory=list)
    report_output: ReportSpec | None = None
    formatter_output: dict[str, Any] = Field(default_factory=dict)

    # Phase 1 agent-readiness metadata.
    # These are additive only and do not change execution flow.
    planner_output: dict[str, Any] | None = None
    current_step: StepType | None = None
    step_status: dict[str, str] = Field(default_factory=dict)
    validation_result: dict[str, Any] = Field(default_factory=dict)
    retry_count: int = 0
    execution_notes: list[str] = Field(default_factory=list)

    # Strict latest generated report memory.
    # Download flow must reuse this exact report and never regenerate another one.
    latest_report: ReportSpec | None = None
    latest_report_query: str | None = None
    latest_report_document_id: str | None = None
    latest_formatter_output: dict[str, Any] = Field(default_factory=dict)

    tables: list[TableSpec] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
