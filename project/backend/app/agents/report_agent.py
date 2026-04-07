from __future__ import annotations

from typing import Any

from app.schemas.report_schema import ReportSpec
from app.services.report_service import ReportService


class ReportAgent:
    """Build and validate a structured report from pipeline outputs.

    Supports:
    - normal report generation
    - download flow where an existing/latest report should be reused
    """

    def __init__(self, report_service: ReportService | None = None) -> None:
        self.report_service = report_service or ReportService()

    def run(self, payload: dict[str, Any]) -> ReportSpec:
        if not isinstance(payload, dict):
            raise ValueError("ReportAgent payload must be a dictionary.")

        route = str(payload.get("route") or "").strip().lower()
        download_requested = bool(payload.get("download_requested", False))

        existing_report = (
            payload.get("existing_report")
            or payload.get("latest_report")
            or payload.get("report")
        )

        parsed_existing = self._coerce_existing_report(existing_report)

        if route == "download_report" and parsed_existing is not None:
            return parsed_existing

        if download_requested and parsed_existing is not None:
            return parsed_existing

        result = self.report_service.build(payload)

        if isinstance(result, ReportSpec):
            return result

        if isinstance(result, dict):
            normalized = self._normalize_report_dict(result)
            try:
                return ReportSpec(**normalized)
            except Exception as exc:
                raise ValueError(
                    f"Report generation returned an invalid report payload: {exc}"
                ) from exc

        if result is None:
            raise ValueError("Report generation failed: service returned None.")

        if isinstance(result, str):
            cleaned = result.strip()
            if not cleaned:
                raise ValueError("Report generation failed: empty string response.")
            return self._fallback_report_from_text(cleaned)

        raise ValueError(
            f"Report generation failed: unsupported result type '{type(result).__name__}'."
        )

    def _coerce_existing_report(self, raw: Any) -> ReportSpec | None:
        if raw is None:
            return None

        if isinstance(raw, ReportSpec):
            return raw

        if isinstance(raw, dict):
            normalized = self._normalize_report_dict(raw)
            try:
                return ReportSpec(**normalized)
            except Exception:
                return None

        if isinstance(raw, str):
            cleaned = raw.strip()
            if not cleaned:
                return None
            return self._fallback_report_from_text(cleaned)

        return None

    def _normalize_report_dict(self, data: dict[str, Any]) -> dict[str, Any]:
        normalized = dict(data or {})

        title = str(normalized.get("title") or "").strip()
        summary = str(normalized.get("summary") or "").strip()
        conclusion = str(normalized.get("conclusion") or "").strip()

        insights = normalized.get("insights")
        recommendations = normalized.get("recommendations")
        sections = normalized.get("sections")

        if not title:
            title = "Business Report"

        if not isinstance(insights, list):
            insights = []
        if not isinstance(recommendations, list):
            recommendations = []
        if not isinstance(sections, list):
            sections = []

        normalized["title"] = title
        normalized["summary"] = summary
        normalized["insights"] = self._clean_text_list(insights, limit=6)
        normalized["recommendations"] = self._clean_text_list(recommendations, limit=4)
        normalized["sections"] = sections
        normalized["conclusion"] = conclusion

        return normalized

    def _clean_text_list(self, items: list[Any], limit: int) -> list[str]:
        cleaned: list[str] = []

        for item in items:
            text = str(item or "").strip()
            if not text:
                continue
            if text not in cleaned:
                cleaned.append(text)
            if len(cleaned) >= limit:
                break

        return cleaned

    def _fallback_report_from_text(self, text: str) -> ReportSpec:
        cleaned = " ".join(str(text or "").split()).strip()

        if not cleaned:
            raise ValueError("Report generation failed: could not build fallback report from empty text.")

        summary = cleaned[:1500]

        try:
            return ReportSpec(
                title="Business Report",
                summary=summary,
                insights=[],
                recommendations=[],
                sections=[],
                conclusion="",
            )
        except Exception as exc:
            raise ValueError(
                f"Report generation failed: could not convert text into ReportSpec: {exc}"
            ) from exc