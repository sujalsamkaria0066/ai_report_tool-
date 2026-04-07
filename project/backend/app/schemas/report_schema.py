from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ReportSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(..., min_length=3, max_length=200)
    summary: str = Field(default="", max_length=4000)
    insights: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    conclusion: str = Field(default="", max_length=1500)

    @field_validator("insights", "recommendations")
    @classmethod
    def clean_string_lists(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()

        for item in value:
            text = str(item).strip()
            if not text:
                continue
            if len(text) > 300:
                text = text[:300].rstrip() + "..."
            if text not in seen:
                seen.add(text)
                cleaned.append(text)

        return cleaned[:10]

    @model_validator(mode="after")
    def validate_meaningful_report(self):
        has_summary = bool(self.summary.strip())
        has_insights = len(self.insights) > 0
        has_recommendations = len(self.recommendations) > 0
        has_conclusion = bool(self.conclusion.strip())

        if not any([has_summary, has_insights, has_recommendations, has_conclusion]):
            raise ValueError("ReportSpec must contain meaningful report content.")

        return self