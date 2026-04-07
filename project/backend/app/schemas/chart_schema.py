from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


ChartType = Literal["bar", "line", "pie", "auto"]
ResolvedChartType = Literal["bar", "line", "pie"]
AggregationType = Literal["count", "sum", "avg"]
ChartStatus = Literal["ok", "no_intent", "invalid_intent", "unsupported"]


class ChartPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chart_type: ChartType = "auto"
    table_name: str = Field(default="", max_length=120)
    x_field: str = Field(default="", max_length=100)
    metric: str = Field(default="count", max_length=100)
    aggregation: AggregationType = "count"
    title: str = Field(default="", max_length=200)

    @field_validator("table_name", "x_field", "metric", "title")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return str(value).strip()


class ChartPlanResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ChartStatus = "ok"
    chart_count: int = Field(default=0, ge=0, le=4)
    plans: list[ChartPlan] = Field(default_factory=list)
    reason: str = Field(default="", max_length=300)

    @field_validator("plans")
    @classmethod
    def validate_plans(cls, value: list[ChartPlan]) -> list[ChartPlan]:
        return list(value)[:4]

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        return str(value).strip()

    @model_validator(mode="after")
    def validate_result(self):
        self.chart_count = max(0, min(int(self.chart_count), 4))

        if self.status == "no_intent":
            self.chart_count = 0
            self.plans = []
            return self

        if self.status in ("invalid_intent", "unsupported"):
            self.plans = []
            if self.chart_count > 0:
                self.chart_count = 0
            return self

        if self.status == "ok":
            if not self.plans:
                self.chart_count = 0
            else:
                self.chart_count = min(self.chart_count or len(self.plans), len(self.plans), 4)

        return self


class ChartSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=100)
    values: list[float | int] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return str(value).strip()

    @field_validator("values")
    @classmethod
    def validate_values(cls, value: list[float | int]) -> list[float | int]:
        return list(value)[:100]


class ChartSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chart_type: ResolvedChartType
    title: str = Field(default="", max_length=200)
    x_axis: list[str] = Field(default_factory=list)
    series: list[ChartSeries] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)
    values: list[float | int] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        return str(value).strip()

    @field_validator("x_axis", "labels")
    @classmethod
    def validate_text_lists(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = str(item).strip()
            if text:
                cleaned.append(text[:100])
        return cleaned[:100]

    @field_validator("values")
    @classmethod
    def validate_numeric_values(cls, value: list[float | int]) -> list[float | int]:
        return list(value)[:100]

    @field_validator("meta")
    @classmethod
    def validate_meta(cls, value: dict[str, Any]) -> dict[str, Any]:
        safe: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                continue
            if isinstance(item, (str, int, float, bool)) or item is None:
                safe[key] = item
        return safe

    @model_validator(mode="after")
    def validate_chart_shape(self):
        if self.chart_type in ("bar", "line"):
            if not self.x_axis:
                raise ValueError(f"{self.chart_type} chart requires x_axis.")
            if not self.series:
                raise ValueError(f"{self.chart_type} chart requires series.")
            for s in self.series:
                if len(s.values) != len(self.x_axis):
                    raise ValueError("Each series length must match x_axis length.")

        if self.chart_type == "pie":
            if not self.labels or not self.values:
                raise ValueError("Pie chart requires labels and values.")
            if len(self.labels) != len(self.values):
                raise ValueError("Pie chart labels and values must have same length.")

        return self