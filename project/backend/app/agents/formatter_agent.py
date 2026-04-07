from __future__ import annotations

import re
from typing import Any

from app.schemas.chart_schema import ChartSpec
from app.schemas.report_schema import ReportSpec
from app.schemas.response_schema import APIResponse
from app.schemas.table_schema import TableSpec
from app.utils.logger import get_logger

logger = get_logger(__name__)


class FormatterAgent:
    """Format pipeline outputs into a frontend-safe structured API response."""

    _MAX_TEXT_LEN = 2000
    _COMPRESSED_PATTERN = re.compile(r"^[A-Za-z0-9+/=]{180,}$")

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        route = str(payload.get("route") or "").strip().lower() or None

        rag_payload = payload.get("rag_output", {}) or {}
        rag_output = self._extract_rag_text(rag_payload)
        rag_sources = self._extract_rag_sources(rag_payload)

        analysis_output = (
            payload.get("analysis_output")
            if isinstance(payload.get("analysis_output"), dict)
            else {}
        )
        chat_output = self._safe_text(
            payload.get("chat_output")
            or payload.get("direct_output")
            or payload.get("llm_output")
            or ""
        )
        errors = self._parse_errors(payload.get("errors") or [])

        latest_report_raw = payload.get("latest_report")

        report_routes = {"report_only", "hybrid", "download_report"}

        if route in report_routes:
            report = self._parse_report(
                latest_report_raw or payload.get("report") or payload.get("report_output")
            )
        else:
            report = None
        charts = self._parse_charts(payload.get("charts") or payload.get("chart_output") or [])
        parsed_tables = self._parse_tables(payload.get("tables") or payload.get("table_output") or [])

        raw_sources = payload.get("sources") or []
        sources = self._parse_sources(list(raw_sources) + rag_sources)

        document_id = payload.get("document_id")
        router_output = payload.get("router_output") or {}
        needs_download = bool(router_output.get("needs_download", False) or route == "download_report")

        download_ready, download_url, file_name, file_type = self._build_download_metadata(
            route=route,
            report=report,
            document_id=document_id,
            query=str(payload.get("query", "")).strip(),
            needs_download=needs_download,
        )

        # Frontend ko abhi tables nahi bhejne
        tables: list[TableSpec] = []

        content = self._build_content(


            query=str(payload.get("query", "")).strip(),
            route=route,
            rag_output=rag_output,
            analysis_output=analysis_output,
            report=report,
            chart_count=len(charts),
            table_count=len(parsed_tables),
            source_count=len(sources),
            errors=errors,
            download_ready=download_ready,
            chat_output=chat_output,
        )

        warnings: list[str] = []
        if errors:
            warnings.extend(errors[:10])

        # IMPORTANT:
        # download_report => report body return nahi karni
        # chart_only => report kabhi return nahi karni
        report_for_response = report if route in {"report_only", "hybrid"} else None

        charts_for_response = [] if route == "download_report" else charts

        response = APIResponse(
            status="partial" if errors else "success",
            content=content,
            report=report_for_response,
            charts=charts_for_response,
            tables=tables,
            sources=sources,
            warnings=warnings,
            document_id=document_id,
            download_ready=download_ready,
            download_url=download_url,
            file_url=download_url,
            file_name=file_name,
            file_type=file_type,
        )

        logger.info(
            "Formatter output summary | route=%s has_report=%s charts=%d tables=%d parsed_tables=%d sources=%d errors=%d content_len=%d download_ready=%s",
            route,
            bool(report_for_response),
            len(charts_for_response),
            len(tables),
            len(parsed_tables),
            len(sources),
            len(errors),
            len(content or ""),
            response.download_ready,
        )
        return response.model_dump()

    def _build_download_metadata(
        self,
        route: str | None,
        report: ReportSpec | None,
        document_id: str | None,
        query: str,
        needs_download: bool,
    ) -> tuple[bool, str | None, str | None, str | None]:
        if not needs_download and route != "download_report":
            return False, None, None, None

        if report is None:
            logger.warning("Download requested but no report found in payload. Using fallback.")
            return True, None, "report.pdf", "application/pdf"

        file_name = self._make_file_name(report.title or "report")
        file_type = "application/pdf"
        return True, None, file_name, file_type

    def _build_content(

        self,
        query: str,
        route: str | None,
        rag_output: str,
        analysis_output: dict[str, Any],
        report: ReportSpec | None,
        chart_count: int,
        table_count: int,
        source_count: int,
        errors: list[str],
        download_ready: bool,
        chat_output: str = "",
    ) -> str:

        if route == "download_report":
            if report is None:
                return "No report available to download. Please generate a report first."
            if download_ready:
                return ""
            return "The report exists, but the download link could not be prepared."

        if route == "chat":
            if chat_output.strip():
                return chat_output[:1500]
            if errors:
                return "I could not generate a chat response right now."[:1500]
            return "How can I help you?"[:1500]

        if route == "report_only":
            if report is not None:
                return ""

            if rag_output:
                return rag_output[:1500]

            if errors:
                return "I could not generate a complete report from the available context."[:1500]

            return "I could not generate a report for this request yet."[:1500]

        if route == "hybrid":
            if report is not None:
                return ""

            if chart_count > 0:
                return self._chart_summary_text(analysis_output, chart_count)[:1500]

            if rag_output:
                return rag_output[:1500]

            if errors:
                return "I could not generate a complete hybrid response from the available context."[:1500]

            return "I could not generate a meaningful hybrid response yet."[:1500]

        if route == "chart_only":
            return self._chart_summary_text(analysis_output, chart_count)[:1500]

        if route == "analysis_only":
            analysis_text = self._analysis_summary_text(analysis_output).strip()
            if analysis_text:
                return analysis_text[:1500]
            if rag_output:
                return rag_output[:1500]
            if errors:
                return "I could not generate a complete analysis from the available context."[:1500]
            return "Analysis completed."[:1500]

        if route == "rag_only":
            if rag_output:
                return rag_output[:1500]
            if errors:
                return "I could not retrieve enough relevant document context."[:1500]
            return "I could not find enough relevant document context for this request."[:1500]

        if report is not None:
            return ""

        if chart_count > 0:
            return self._chart_summary_text(analysis_output, chart_count)[:1500]

        if rag_output:
            return rag_output[:1500]

        if route is None:
            return "I could not determine how to process your request."[:1500]

        if errors:
            return "I could not generate a complete answer from the available context."[:1500]

        return "I could not generate a meaningful response for this request yet."[:1500]



    @staticmethod
    def _report_summary_text(report: ReportSpec) -> str:
        if report.summary and report.summary.strip():
            return report.summary.strip()

        if report.insights:
            return f"{report.title.strip()}: {report.insights[0].strip()}"

        return report.title.strip() or "Your report is ready."

    @staticmethod
    def _analysis_summary_text(analysis_output: dict[str, Any]) -> str:
        summary = analysis_output.get("summary", {}) if isinstance(analysis_output, dict) else {}
        if not isinstance(summary, dict):
            return "Analysis completed."

        numeric_fields = summary.get("numeric_fields", []) or []
        table_count = summary.get("table_count", 0) or 0
        insights = summary.get("derived_insights", []) or []
        warnings = summary.get("warnings", []) or []

        if insights:
            return str(insights[0]).strip()

        if numeric_fields:
            return (
                f"Analysis completed across {table_count} table(s). "
                f"Detected numeric fields: {', '.join(map(str, numeric_fields[:5]))}."
            )

        if warnings:
            return f"Analysis completed with limitations: {str(warnings[0]).strip()}"

        return "Analysis completed."

    @staticmethod
    def _chart_summary_text(analysis_output: dict[str, Any], chart_count: int) -> str:
        if chart_count > 0:
            return f"{chart_count} chart(s) generated successfully."

        summary = analysis_output.get("summary", {}) if isinstance(analysis_output, dict) else {}
        warnings = summary.get("warnings", []) if isinstance(summary, dict) else []

        if warnings:
            return f"I could not generate charts. {str(warnings[0]).strip()}"

        return "I could not generate charts due to insufficient structured data."

    @staticmethod
    def _extract_rag_text(rag_output: Any) -> str:
        if isinstance(rag_output, dict):
            value = rag_output.get("content", "")
        else:
            value = rag_output
        return FormatterAgent._safe_text_static(value)

    @staticmethod
    def _extract_rag_sources(rag_output: Any) -> list[str]:
        if not isinstance(rag_output, dict):
            return []
        sources = rag_output.get("sources", []) or []
        return [str(item).strip() for item in sources if str(item).strip()]

    def _parse_report(self, raw: Any) -> ReportSpec | None:
        if raw is None:
            return None
        if isinstance(raw, ReportSpec):
            return raw
        if isinstance(raw, dict):
            try:
                return ReportSpec(**raw)
            except Exception:
                logger.warning("Dropping malformed report payload.")
                return None
        logger.warning("Dropping non-dict report payload of type %s.", type(raw).__name__)
        return None

    def _parse_charts(self, raw_charts: list[Any]) -> list[ChartSpec]:
        charts: list[ChartSpec] = []
        for item in raw_charts:
            try:
                if isinstance(item, ChartSpec):
                    charts.append(item)
                elif isinstance(item, dict):
                    charts.append(ChartSpec(**item))
                else:
                    logger.warning("Dropping non-dict chart payload of type %s.", type(item).__name__)
            except Exception:
                logger.warning("Dropping malformed chart payload.")
        return charts

    def _parse_tables(self, raw_tables: list[Any]) -> list[TableSpec]:
        tables: list[TableSpec] = []
        for item in raw_tables:
            if not isinstance(item, (dict, TableSpec)):
                logger.warning("Dropping non-dict table payload of type %s.", type(item).__name__)
                continue

            candidate = item.model_dump() if isinstance(item, TableSpec) else item
            if not self._is_safe_table(candidate):
                logger.warning("Dropping unsafe or malformed table payload.")
                continue

            try:
                tables.append(TableSpec(**candidate))
            except Exception:
                logger.warning("Dropping table payload that failed schema validation.")
        return tables

    def _parse_sources(self, raw_sources: list[Any]) -> list[str]:
        clean_sources: list[str] = []
        seen: set[str] = set()

        for source in raw_sources:
            if isinstance(source, bytes):
                logger.warning("Dropping bytes source payload.")
                continue

            value = str(source).strip()
            if not value:
                continue
            if self._looks_unsafe_text(value):
                logger.warning("Dropping unsafe source payload.")
                continue
            if value in seen:
                continue

            seen.add(value)
            clean_sources.append(value)

        return clean_sources[:20]

    def _parse_errors(self, raw_errors: list[Any]) -> list[str]:
        clean: list[str] = []
        for item in raw_errors:
            text = str(item).strip()
            if text:
                clean.append(text[:300])
        return clean[:20]

    def _is_safe_table(self, candidate: dict[str, Any]) -> bool:
        name = candidate.get("name")
        columns = candidate.get("columns")
        rows = candidate.get("rows")

        if not isinstance(name, str) or not name.strip():
            return False
        if not isinstance(columns, list) or not all(isinstance(col, str) and col.strip() for col in columns):
            return False
        if not isinstance(rows, list):
            return False

        for row in rows:
            if not isinstance(row, dict):
                return False
            for key, value in row.items():
                if not isinstance(key, str):
                    return False
                if isinstance(value, bytes):
                    return False
                if isinstance(value, (dict, list, set, tuple)):
                    return False
                if isinstance(value, str) and self._looks_unsafe_text(value):
                    return False

        return True

    def _looks_unsafe_text(self, value: str) -> bool:
        text = value.strip()
        if not text:
            return False
        if len(text) > self._MAX_TEXT_LEN:
            return True
        if self._COMPRESSED_PATTERN.match(text):
            return True
        return False

    def _safe_text(self, value: Any) -> str:
        return self._safe_text_static(value)

    @staticmethod
    def _safe_text_static(value: Any) -> str:
        if value is None:
            return ""
        text = str(value).strip()
        if not text:
            return ""
        if len(text) > FormatterAgent._MAX_TEXT_LEN:
            return ""
        if FormatterAgent._COMPRESSED_PATTERN.match(text):
            return ""
        return text[:1500]

    @staticmethod
    def _make_file_name(title: str) -> str:
        base = str(title or "report").strip().lower()
        base = re.sub(r"[^a-z0-9]+", "-", base)
        base = re.sub(r"-+", "-", base).strip("-")
        if not base:
            base = "report"
        return f"{base}.pdf"