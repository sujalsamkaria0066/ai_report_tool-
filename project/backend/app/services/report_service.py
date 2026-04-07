from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from typing import Any

from app.prompts.report_prompt import build_report_prompt
from app.schemas.report_schema import ReportSpec
from app.services.llm_service import LLMService


class ReportService:
    """Build grounded reports that adapt to the type and quality of available evidence."""

    GENERIC_MARKERS = (
        "data-driven decision making",
        "general business principles",
        "growth opportunities",
        "maximize efficiency",
        "optimize performance",
        "strategic opportunities",
        "business can improve",
        "the answer cannot be fully determined",
        "comprehensive analysis could not be conducted",
        "more detailed and accurate report",
    )

    METRIC_TOKENS = (
        "sales",
        "revenue",
        "profit",
        "amount",
        "quantity",
        "cost",
        "price",
        "margin",
        "units",
        "income",
        "value",
        "expense",
        "total",
    )

    IDENTIFIER_TOKENS = (
        "id",
        "_id",
        "identifier",
        "code",
        "phone",
        "mobile",
        "zip",
        "postal",
        "pincode",
    )

    def __init__(self, llm_service: LLMService | None = None) -> None:
        self.llm_service = llm_service or LLMService()

    def build(self, payload: dict[str, Any]) -> ReportSpec:
        query = str(payload.get("query", "")).strip()

        rag_payload = payload.get("rag_output", {}) or {}
        rag_text = self._extract_rag_text(rag_payload)
        rag_sources = self._extract_rag_sources(rag_payload)

        analysis_output = payload.get("analysis_output", {}) or {}

        tables = [
            item.model_dump() if hasattr(item, "model_dump") else item
            for item in (payload.get("tables", []) or [])
        ]
        charts = [
            item.model_dump() if hasattr(item, "model_dump") else item
            for item in (payload.get("charts", []) or [])
        ]

        derived = self._derive_table_facts(tables)
        mode = self._detect_report_mode(
            rag_text=rag_text,
            derived=derived,
            tables=tables,
            analysis_output=analysis_output,
        )

        analysis_summary = self._analysis_summary(
            analysis_output=analysis_output,
            rag_text=rag_text,
            derived=derived,
            mode=mode,
        )
        table_summary = self._table_summary(
            tables=tables,
            rag_text=rag_text,
            derived=derived,
            mode=mode,
        )
        chart_summary = self._chart_metadata_summary(charts)
        limitations = self._limitations(
            rag_output=rag_text,
            analysis_output=analysis_output,
            tables=tables,
            derived=derived,
            mode=mode,
        )

        prompt = build_report_prompt(
            query=query,
            rag_text=rag_text,
            analysis_summary=analysis_summary,
            table_summary=table_summary,
            chart_summary=chart_summary,
            report_mode=mode,
        )

        llm_result = self._try_llm_report(prompt)

        if llm_result is not None and not self._looks_generic_report(
            report=llm_result,
            rag_text=rag_text,
            derived=derived,
            mode=mode,
        ):
            return llm_result

        return ReportSpec(
            title=self._build_title(
                query=query,
                rag_output=rag_text,
                derived=derived,
                mode=mode,
            ),
            summary=self._build_summary(
                query=query,
                rag_output=rag_text,
                analysis_summary=analysis_summary,
                limitations=limitations,
                derived=derived,
                mode=mode,
            ),
            insights=self._build_insights(
                rag_output=rag_text,
                analysis_output=analysis_output,
                table_summary=table_summary,
                charts=charts,
                limitations=limitations,
                rag_sources=rag_sources,
                derived=derived,
                mode=mode,
            ),
            recommendations=self._build_recommendations(
                analysis_output=analysis_output,
                rag_output=rag_text,
                limitations=limitations,
                derived=derived,
                mode=mode,
            ),
            conclusion=self._build_conclusion(
                limitations=limitations,
                rag_output=rag_text,
                derived=derived,
                mode=mode,
            ),
        )

    def _detect_report_mode(
        self,
        rag_text: str,
        derived: dict[str, Any],
        tables: list[dict[str, Any]],
        analysis_output: dict[str, Any] | None = None,
    ) -> str:
        analysis_output = analysis_output or {}
        summary = analysis_output.get("summary", {}) or {}

        if derived.get("has_kpi_metrics"):
            return "performance"

        if derived.get("is_operational_dataset"):
            return "operational"

        if rag_text and tables:
            if summary.get("table_count") or derived.get("row_count"):
                return "mixed"

        if rag_text and not tables:
            return "narrative"

        if tables and not rag_text:
            if derived.get("row_count"):
                return "tabular_limited"

        return "limited"

    def _try_llm_report(self, prompt: str) -> ReportSpec | None:
        raw = self.llm_service.generate_json(prompt)
        text = str(raw or "").strip()

        if not text:
            print("REPORT LLM EMPTY RESPONSE")
            return None

        if text.startswith("```"):
            lines = text.splitlines()
            if len(lines) >= 3:
                text = "\n".join(lines[1:-1]).strip()

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            print("REPORT JSON PARSE FAILED")
            print(text[:1000])
            match = re.search(r"\{.*\}", text, flags=re.DOTALL)
            if not match:
                return None
            try:
                parsed = json.loads(match.group(0))
            except json.JSONDecodeError:
                print("REPORT REGEX JSON PARSE FAILED")
                return None

        if not isinstance(parsed, dict):
            print("REPORT PARSED NON-DICT")
            return None

        try:
            return ReportSpec(**parsed)
        except Exception as exc:
            print("REPORT SCHEMA VALIDATION FAILED:", exc)
            print(parsed)
            return None

    def _looks_generic_report(
        self,
        report: ReportSpec,
        rag_text: str,
        derived: dict[str, Any],
        mode: str,
    ) -> bool:
        combined = " ".join(
            [
                report.title or "",
                report.summary or "",
                " ".join(report.insights or []),
                " ".join(report.recommendations or []),
                report.conclusion or "",
            ]
        ).lower()

        generic_hits = sum(1 for marker in self.GENERIC_MARKERS if marker in combined)

        rag_keywords = set(re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", rag_text.lower()))
        rag_keywords -= {
            "the",
            "and",
            "for",
            "with",
            "this",
            "that",
            "from",
            "were",
            "have",
            "has",
            "had",
            "into",
            "about",
            "document",
            "report",
            "summary",
            "context",
            "provided",
            "retrieved",
        }

        report_words = set(re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", combined))
        overlap = len(rag_keywords.intersection(report_words))

        derived_tokens = set()
        for token in derived.get("columns", [])[:20]:
            if token:
                derived_tokens.add(str(token).lower())
        for token in derived.get("top_dimensions", [])[:10]:
            if token:
                derived_tokens.add(str(token).lower())
        for token in derived.get("metric_columns", [])[:10]:
            if token:
                derived_tokens.add(str(token).lower())

        derived_overlap = len(derived_tokens.intersection(report_words))

        if generic_hits >= 1 and overlap < 3 and derived_overlap < 2:
            return True

        if mode == "operational":
            banned_operational_phrases = (
                "growth opportunities",
                "optimize performance",
                "maximize efficiency",
                "strategic opportunities",
            )
            if any(phrase in combined for phrase in banned_operational_phrases):
                return True

        if not rag_text and generic_hits >= 1:
            return True

        return False

    @staticmethod
    def _extract_rag_text(rag_output: Any) -> str:
        if not isinstance(rag_output, dict):
            return ReportService._sanitize_text(rag_output)

        value = str(rag_output.get("content", "") or "").strip()
        weak_markers = (
            "could not find relevant context",
            "could not determine",
            "embedding_failed",
            "no_context",
        )

        if value and not any(marker in value.lower() for marker in weak_markers):
            return ReportService._sanitize_text(value)

        chunks = rag_output.get("chunks", []) or []
        chunk_texts: list[str] = []

        for item in chunks[:6]:
            if not isinstance(item, dict):
                continue
            text = str(item.get("content", "") or "").strip()
            if text:
                chunk_texts.append(text)

        return ReportService._sanitize_text(" ".join(chunk_texts))

    @staticmethod
    def _extract_rag_sources(rag_output: Any) -> list[str]:
        if not isinstance(rag_output, dict):
            return []
        sources = rag_output.get("sources", []) or []
        return [str(item).strip() for item in sources if str(item).strip()]

    @staticmethod
    def _sanitize_text(value: Any) -> str:
        text = str(value or "").strip()
        if not text:
            return ""

        for phrase in (
            "Based on retrieved context,",
            "According to the provided context,",
            "Here is a grounded summary:",
            "I found relevant context for",
        ):
            text = text.replace(phrase, "").strip()

        text = re.sub(r"\s+", " ", text).strip()
        return text[:4000]

    def _derive_table_facts(self, tables: list[dict[str, Any]]) -> dict[str, Any]:
        facts: dict[str, Any] = {
            "table_count": 0,
            "row_count": 0,
            "columns": [],
            "date_columns": [],
            "metric_columns": [],
            "dimension_columns": [],
            "top_dimensions": [],
            "top_states": [],
            "top_regions": [],
            "top_cities": [],
            "top_retailers": [],
            "date_min": "",
            "date_max": "",
            "has_kpi_metrics": False,
            "is_operational_dataset": False,
        }

        if not tables:
            return facts

        all_columns: list[str] = []
        all_dates: list[datetime] = []
        dimension_values: dict[str, Counter] = {
            "state": Counter(),
            "region": Counter(),
            "city": Counter(),
            "retailer": Counter(),
        }

        total_rows = 0

        for table in tables:
            if not isinstance(table, dict):
                continue

            facts["table_count"] += 1
            rows = table.get("rows") or table.get("preview") or []
            if isinstance(rows, list):
                total_rows += len(rows)

            columns = table.get("columns") or []
            if not columns and rows and isinstance(rows, list) and rows and isinstance(rows[0], dict):
                columns = list(rows[0].keys())

            safe_columns = [str(col).strip() for col in columns if str(col).strip()]
            all_columns.extend(safe_columns)

            for col in safe_columns:
                lower = col.lower()
                if self._is_identifier_column_name(lower):
                    continue
                if self._is_metric_column_name(lower):
                    facts["metric_columns"].append(col)
                elif self._is_date_column_name(lower):
                    facts["date_columns"].append(col)
                else:
                    facts["dimension_columns"].append(col)

            for row in rows[:300]:
                if not isinstance(row, dict):
                    continue

                for field in ("state", "region", "city", "retailer"):
                    value = row.get(field)
                    if value not in (None, ""):
                        dimension_values[field][str(value).strip()] += 1

                for key, value in row.items():
                    if value in (None, ""):
                        continue
                    if self._is_date_column_name(str(key).lower()):
                        parsed = self._parse_date(str(value).strip())
                        if parsed:
                            all_dates.append(parsed)

        facts["row_count"] = total_rows
        facts["columns"] = self._dedupe_preserve(all_columns)
        facts["date_columns"] = self._dedupe_preserve(facts["date_columns"])
        facts["metric_columns"] = self._dedupe_preserve(facts["metric_columns"])
        facts["dimension_columns"] = self._dedupe_preserve(facts["dimension_columns"])

        facts["top_states"] = [item[0] for item in dimension_values["state"].most_common(3)]
        facts["top_regions"] = [item[0] for item in dimension_values["region"].most_common(3)]
        facts["top_cities"] = [item[0] for item in dimension_values["city"].most_common(3)]
        facts["top_retailers"] = [item[0] for item in dimension_values["retailer"].most_common(3)]

        top_dims: list[str] = []
        for key in ("retailer", "region", "state", "city"):
            top_dims.extend([item[0] for item in dimension_values[key].most_common(2)])
        facts["top_dimensions"] = self._dedupe_preserve(top_dims)

        if all_dates:
            facts["date_min"] = min(all_dates).strftime("%Y-%m-%d")
            facts["date_max"] = max(all_dates).strftime("%Y-%m-%d")

        facts["has_kpi_metrics"] = len(facts["metric_columns"]) > 0
        facts["is_operational_dataset"] = (
            facts["row_count"] > 0
            and not facts["has_kpi_metrics"]
            and (len(facts["date_columns"]) > 0 or len(facts["dimension_columns"]) > 0)
        )

        return facts

    @staticmethod
    def _dedupe_preserve(items: list[str]) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()
        for item in items:
            clean = str(item).strip()
            if clean and clean not in seen:
                seen.add(clean)
                out.append(clean)
        return out

    def _is_identifier_column_name(self, name: str) -> bool:
        name = str(name or "").strip().lower()
        if not name:
            return False
        if name == "id":
            return True
        return any(token in name for token in self.IDENTIFIER_TOKENS)

    def _is_metric_column_name(self, name: str) -> bool:
        name = str(name or "").strip().lower()
        if not name or self._is_identifier_column_name(name):
            return False
        return any(token in name for token in self.METRIC_TOKENS)

    @staticmethod
    def _is_date_column_name(name: str) -> bool:
        name = str(name or "").strip().lower()
        return any(token in name for token in ("date", "time", "month", "year", "day"))

    @staticmethod
    def _parse_date(value: str) -> datetime | None:
        text = str(value or "").strip()
        if not text:
            return None

        formats = [
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%m-%d-%Y",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%Y/%m/%d",
            "%Y-%m",
            "%b %Y",
            "%B %Y",
            "%Y",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
        ]

        for fmt in formats:
            try:
                return datetime.strptime(text, fmt)
            except Exception:
                continue
        return None

    def _build_title(
        self,
        query: str,
        rag_output: str,
        derived: dict[str, Any],
        mode: str,
    ) -> str:
        retailer = derived.get("top_retailers", [])
        if retailer:
            if mode == "operational":
                return f"{retailer[0]} Operational Report"
            return f"{retailer[0]} Performance Report"

        subject = self._detect_subject(rag_output)
        if subject:
            if mode == "narrative":
                return f"Document Summary: {subject}"
            if mode == "mixed":
                return f"Document Analysis Report: {subject}"
            return f"Business Report: {subject}"

        if query:
            trimmed = query[:80].rstrip(" ?.!") or "Generated Report"
            return f"Business Report: {trimmed}"

        if mode == "limited":
            return "Limited Evidence Report"

        return "Business Report"

    @staticmethod
    def _detect_subject(rag_output: str) -> str:
        if not rag_output:
            return ""
        sentences = [part.strip() for part in rag_output.replace("\n", " ").split(".") if part.strip()]
        if not sentences:
            return ""
        first = re.sub(r"\s+", " ", sentences[0]).strip()
        return first[:60]

    def _analysis_summary(
        self,
        analysis_output: dict[str, Any],
        rag_text: str = "",
        derived: dict[str, Any] | None = None,
        mode: str = "limited",
    ) -> str:
        derived = derived or {}
        summary = analysis_output.get("summary", {}) or {}
        status = str(analysis_output.get("status", "") or "").strip().lower()

        if status != "ok":
            if rag_text:
                return "Structured analysis was limited, so the report relies primarily on retrieved document context."
            return "Structured analysis was not available."

        table_count = int(summary.get("table_count", 0) or derived.get("table_count", 0) or 0)
        readable_count = int(summary.get("readable_table_count", 0) or 0)
        numeric_count = int(summary.get("numeric_field_count", 0) or 0)
        derived_insights = summary.get("derived_insights", []) or []

        if derived_insights:
            return f"{readable_count or table_count} table(s) were processed. Key grounded finding: {derived_insights[0]}"

        if table_count == 0:
            if rag_text:
                return "No structured tables were available, so the report is grounded mainly in document text."
            return "No tables were available for structured analysis."

        if mode == "performance":
            return (
                f"{readable_count or table_count} table(s) were processed, with {numeric_count} numeric field(s) "
                f"supporting KPI-oriented analysis."
            )

        if mode == "operational":
            return (
                f"{readable_count or table_count} table(s) were processed. "
                f"The available data supports descriptive operational reporting more strongly than KPI-based performance analysis."
            )

        if mode == "mixed":
            return (
                f"{readable_count or table_count} table(s) were processed alongside retrieved narrative context."
            )

        return (
            f"{readable_count or table_count} of {table_count} table(s) were readable, "
            f"with {numeric_count} numeric field(s) detected."
        )

    def _table_summary(
        self,
        tables: list[dict[str, Any]],
        rag_text: str = "",
        derived: dict[str, Any] | None = None,
        mode: str = "limited",
    ) -> str:
        derived = derived or {}

        if not tables:
            if rag_text:
                return "No structured tables were extracted; narrative document content was used."
            return "No extracted tables were provided to the report stage."

        parts: list[str] = []

        if derived.get("row_count"):
            parts.append(f"{derived['row_count']} row(s) detected")
        if derived.get("columns"):
            parts.append(f"Columns: {', '.join(derived['columns'][:8])}")
        if derived.get("metric_columns"):
            parts.append(f"Metric-style fields: {', '.join(derived['metric_columns'][:5])}")
        if derived.get("date_min") and derived.get("date_max"):
            parts.append(f"Date range: {derived['date_min']} to {derived['date_max']}")

        if derived.get("top_regions"):
            parts.append(f"Regions observed: {', '.join(derived['top_regions'])}")
        if derived.get("top_states"):
            parts.append(f"States observed: {', '.join(derived['top_states'])}")
        if derived.get("top_cities"):
            parts.append(f"Cities observed: {', '.join(derived['top_cities'])}")
        if derived.get("top_retailers"):
            parts.append(f"Retailers observed: {', '.join(derived['top_retailers'])}")

        if mode == "performance" and not derived.get("metric_columns"):
            parts.append("No strong KPI metric fields were detected despite structured table availability.")

        if not parts:
            safe_items: list[str] = []
            for index, table in enumerate(tables, start=1):
                if not isinstance(table, dict):
                    continue
                name = str(table.get("name") or f"table_{index}")
                row_count = int(table.get("row_count") or len(table.get("rows") or []) or 0)
                column_count = len(table.get("columns") or [])
                safe_items.append(f"{name}: {row_count} row(s), {column_count} column(s)")
            return "; ".join(safe_items[:5])

        return ". ".join(parts)

    @staticmethod
    def _chart_metadata_summary(charts: list[dict[str, Any]]) -> str:
        if not charts:
            return "No charts were generated for this report."
        parts: list[str] = []
        for chart in charts:
            if not isinstance(chart, dict):
                continue
            chart_type = chart.get("chart_type") or chart.get("type") or "unknown"
            title = chart.get("title", "Untitled")
            parts.append(f"{chart_type}: {title}")
        return "; ".join(parts[:5])

    def _limitations(
        self,
        rag_output: str,
        analysis_output: dict[str, Any],
        tables: list[dict[str, Any]],
        derived: dict[str, Any] | None = None,
        mode: str = "limited",
    ) -> list[str]:
        derived = derived or {}
        limitations: list[str] = []
        summary = analysis_output.get("summary", {}) or {}

        has_rag_context = bool(rag_output and "could not find relevant context" not in rag_output.lower())

        if not has_rag_context:
            limitations.append("Retrieved document context was limited.")

        table_count = int(summary.get("table_count", 0) or derived.get("table_count", 0) or len(tables))
        readable_count = int(summary.get("readable_table_count", 0) or 0)
        numeric_count = int(summary.get("numeric_field_count", 0) or 0)

        if table_count > 0 and readable_count == 0 and tables:
            limitations.append("Extracted tables were not fully readable for structured analysis.")

        if not has_rag_context and table_count == 0:
            limitations.append("No usable document context or table data was available.")

        if mode in {"operational", "tabular_limited"}:
            limitations.append("The available data supports descriptive reporting more strongly than KPI-based performance analysis.")

        if mode == "limited":
            limitations.append("The evidence base was limited across retrieved context and structured tables.")

        if mode == "performance" and numeric_count == 0:
            limitations.append("Strong KPI-oriented numeric fields were not consistently available.")

        for warning in (summary.get("warnings") or []):
            warning_text = str(warning).strip()
            if warning_text:
                limitations.append(warning_text)

        return self._dedupe_preserve(limitations)[:4]

    def _build_summary(
            self,
            query: str,
            rag_output: str,
            analysis_summary: str,
            limitations: list[str],
            derived: dict[str, Any],
            mode: str,
    ) -> str:
        sentences: list[str] = []

        if mode == "performance":
            base = "The available document and extracted data support a KPI-oriented performance report."
            if derived.get("metric_columns"):
                base += f" Detected metric-style fields include {', '.join(derived['metric_columns'][:3])}."
            if derived.get("date_min") and derived.get("date_max"):
                base += f" The observed time coverage runs from {derived['date_min']} to {derived['date_max']}."
            if derived.get("row_count"):
                base += f" Approximately {derived['row_count']} record(s) contribute to the structured analysis."
            sentences.append(base)

        elif mode == "operational":
            base = "The available document and extracted table data support a descriptive operational summary."
            if derived.get("row_count"):
                base += f" A total of {derived['row_count']} record(s) were identified."
            if derived.get("date_min") and derived.get("date_max"):
                base += f" The observed date coverage runs from {derived['date_min']} to {derived['date_max']}."
            if derived.get("dimension_columns"):
                base += f" The dataset is organized mainly through descriptive fields such as {', '.join(derived['dimension_columns'][:3])}."
            sentences.append(base)

        elif mode == "narrative":
            subject = self._detect_subject(rag_output)
            if subject:
                sentences.append(
                    f"The report is grounded primarily in retrieved narrative document context related to {subject}."
                )
            else:
                sentences.append("The report is grounded primarily in retrieved narrative document context.")

        elif mode == "mixed":
            sentences.append("The report combines retrieved document context with extracted structured data.")
            if derived.get("row_count"):
                sentences.append(f"The structured portion includes approximately {derived['row_count']} record(s).")
            if derived.get("metric_columns"):
                sentences.append(
                    f"Detected measurable fields such as {', '.join(derived['metric_columns'][:3])} add quantitative support to the narrative context."
                )

        elif mode == "tabular_limited":
            sentences.append("The report is based mainly on structured table evidence with limited narrative context.")
            if derived.get("row_count"):
                sentences.append(
                    f"Approximately {derived['row_count']} row(s) were available for descriptive reporting.")
            if derived.get("columns"):
                sentences.append(
                    f"The available structure includes fields such as {', '.join(derived['columns'][:5])}.")

        else:
            if rag_output:
                sentences.append("The report is based on limited retrieved document evidence.")
            elif query:
                sentences.append(f"This report addresses the request: {query.rstrip('.')}.")
            else:
                sentences.append("This report is based on limited available evidence.")

        if derived.get("top_retailers") or derived.get("top_regions") or derived.get("top_states"):
            parts: list[str] = []
            if derived.get("top_retailers"):
                parts.append(f"retailers such as {', '.join(derived['top_retailers'][:2])}")
            if derived.get("top_regions"):
                parts.append(f"regions such as {', '.join(derived['top_regions'][:2])}")
            if derived.get("top_states"):
                parts.append(f"states such as {', '.join(derived['top_states'][:2])}")
            if parts:
                sentences.append("The available evidence includes " + ", ".join(parts) + ".")

        if analysis_summary:
            sentences.append(analysis_summary)

        if derived.get("metric_columns"):
            sentences.append(
                "The presence of measurable fields allows the report to go beyond simple description and support structured interpretation.")
        elif derived.get("dimension_columns"):
            sentences.append(
                "The available data is more descriptive than KPI-heavy, so the report focuses primarily on coverage, entities, and structure.")

        if limitations:
            sentences.append(f"A key limitation is that {limitations[0].rstrip('.')}.")

        return " ".join(sentences)[:1400].strip()
    def _build_insights(
            self,
            rag_output: str,
            analysis_output: dict[str, Any],
            table_summary: str,
            charts: list[dict[str, Any]],
            limitations: list[str],
            rag_sources: list[str] | None = None,
            derived: dict[str, Any] | None = None,
            mode: str = "limited",
    ) -> list[str]:
        derived = derived or {}
        summary = analysis_output.get("summary", {}) or {}
        insights: list[str] = []

        # 1. DATA SCALE (EXPLANATORY)
        if derived.get("row_count"):
            insights.append(
                f"The dataset contains approximately {derived['row_count']} records, indicating the scale of available information for analysis."
            )

        # 2. STRUCTURE EXPLANATION
        if derived.get("columns"):
            insights.append(
                f"The dataset includes structured fields such as {', '.join(derived['columns'][:6])}, which define how the information is organized."
            )

        # 3. METRIC EXPLANATION
        if derived.get("metric_columns"):
            insights.append(
                f"Key measurable fields include {', '.join(derived['metric_columns'][:4])}, enabling quantitative evaluation of the dataset."
            )

        # 4. DATE RANGE EXPLANATION
        if derived.get("date_min") and derived.get("date_max"):
            insights.append(
                f"The data spans from {derived['date_min']} to {derived['date_max']}, allowing potential time-based trend analysis."
            )

        # 5. CATEGORY EXPLANATION
        if derived.get("top_regions"):
            insights.append(
                f"The dataset covers regions such as {', '.join(derived['top_regions'][:3])}, indicating geographic segmentation."
            )

        if derived.get("top_retailers"):
            insights.append(
                f"Entities such as {', '.join(derived['top_retailers'][:3])} appear in the dataset, suggesting entity-level tracking."
            )

        # 6. ANALYSIS INSIGHTS (UPGRADED)
        derived_insights = summary.get("derived_insights", []) or []
        for item in derived_insights[:3]:
            clean = str(item).strip()
            if clean:
                insights.append(clean)

        # 7. DATA TYPE INTERPRETATION
        if not derived.get("metric_columns"):
            insights.append(
                "The dataset appears more descriptive than metric-driven, which limits quantitative performance analysis."
            )

        # 8. CHART SUPPORT
        if charts:
            insights.append(
                f"{len(charts)} chart(s) were generated, indicating that parts of the dataset support visual analysis."
            )

        # 9. LIMITATION EXPLANATION
        if limitations:
            insights.append(
                f"The depth of analysis is constrained because {limitations[0].rstrip('.')}, which impacts the strength of conclusions."
            )

        return self._dedupe_preserve(insights)[:6]

    def _build_recommendations(
        self,
        analysis_output: dict[str, Any],
        rag_output: str,
        limitations: list[str],
        derived: dict[str, Any],
        mode: str,
    ) -> list[str]:
        recommendations: list[str] = []
        summary = analysis_output.get("summary", {}) or {}

        if mode == "operational":
            if derived.get("date_columns"):
                recommendations.append(
                    f"Use {derived['date_columns'][0]} for consistent time-based tracking of record counts."
                )
            if limitations:
                recommendations.append(
                    "Add metric fields such as sales, revenue, quantity, or amount if KPI-based reporting is required."
                )
            return self._dedupe_preserve(recommendations)[:4]

        if mode == "performance":
            key_metrics = summary.get("key_metrics", []) or []
            if key_metrics:
                metrics = [str(metric.get("field")) for metric in key_metrics[:3] if metric.get("field")]
                if metrics:
                    recommendations.append(
                        f"Prioritize routine monitoring for these supported metrics: {', '.join(metrics)}."
                    )
            elif derived.get("metric_columns"):
                recommendations.append(
                    f"Focus follow-up reporting on the detected KPI-style fields: {', '.join(derived['metric_columns'][:3])}."
                )

        if mode == "narrative":
            if rag_output:
                recommendations.append(
                    "Use the retrieved narrative document context as the primary basis for any follow-up interpretation."
                )

        if mode == "mixed":
            recommendations.append(
                "Cross-check narrative findings against the extracted structured fields before drawing stronger conclusions."
            )

        if mode in {"limited", "tabular_limited"} and limitations:
            recommendations.append(limitations[0].rstrip(".") + ".")

        if not recommendations and rag_output:
            recommendations.append(
                "Maintain reporting based on the currently retrieved document evidence and expand structured fields only where needed."
            )

        return self._dedupe_preserve(recommendations)[:4]

    def _build_conclusion(
            self,
            limitations: list[str],
            rag_output: str = "",
            derived: dict[str, Any] | None = None,
            mode: str = "limited",
    ) -> str:
        derived = derived or {}

        if mode == "performance":
            conclusion = "The available evidence supports a KPI-oriented report grounded in retrieved context and structured data."
            if derived.get("metric_columns"):
                conclusion += f" The strongest measurable fields include {', '.join(derived['metric_columns'][:3])}."
            if limitations:
                conclusion += " Final interpretation remains constrained by the completeness of the available inputs."
            return conclusion

        if mode == "operational":
            conclusion = (
                "The available evidence supports a descriptive operational report across the extracted records, dates, and location-related fields."
            )
            if derived.get("row_count"):
                conclusion += f" The dataset includes approximately {derived['row_count']} record(s), which supports coverage-based reporting."
            conclusion += " It does not strongly support KPI-based performance conclusions."
            return conclusion

        if mode == "narrative":
            subject = self._detect_subject(rag_output)
            if subject:
                return f"This report is grounded primarily in retrieved narrative document context related to {subject}."
            return "This report is grounded primarily in retrieved narrative document context."

        if mode == "mixed":
            conclusion = "This report is grounded in both retrieved document context and extracted structured evidence."
            if derived.get("row_count"):
                conclusion += f" The structured portion includes approximately {derived['row_count']} record(s)."
            return conclusion

        if mode == "tabular_limited":
            conclusion = "This report is grounded mainly in structured table evidence with limited narrative context."
            if derived.get("columns"):
                conclusion += f" The available structured fields include {', '.join(derived['columns'][:4])}."
            return conclusion

        if rag_output and limitations:
            return "This is a partial report grounded in limited retrieved context and structured evidence."

        if rag_output:
            return "This report is grounded in the available retrieved document context."

        if limitations:
            return "This is a partial report based on limited available evidence."

        return "This report is grounded in the available retrieved context and structured data."