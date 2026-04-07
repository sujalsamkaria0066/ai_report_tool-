from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime
from typing import Any

from app.prompts.analysis_prompt import ANALYSIS_PROMPT
from app.schemas.table_schema import TableSpec
from app.services.llm_service import LLMService
from app.utils.logger import get_logger


logger = get_logger(__name__)


class AnalysisAgent:
    """
    Deterministic analysis stage for normalized table specs.

    Flow:
    1. Build deterministic summary from tables
    2. Optionally refine/normalize through LLM prompt
    3. Return schema-safe structured summary only
    """

    def __init__(self, llm_service: LLMService | None = None) -> None:
        self.llm_service = llm_service or LLMService()

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        tables = self._extract_tables(payload)
        query = str(payload.get("query", "")).strip()

        if not tables:
            return {
                "status": "no_data",
                "message": "No table data available for analysis.",
                "summary": self._empty_summary(
                    query=query,
                    warnings=["No tables were provided."],
                ),
            }

        deterministic_summary = self._build_deterministic_summary(
            tables=tables,
            query=query,
        )

        llm_summary = self._refine_with_prompt(
            query=query,
            tables=tables,
            deterministic_summary=deterministic_summary,
        )

        final_summary = self._merge_summary(
            base=deterministic_summary,
            refined=llm_summary,
        )

        logger.info(
            "Analysis completed | tables=%d readable=%d numeric=%d warnings=%d",
            final_summary["table_count"],
            final_summary["readable_table_count"],
            final_summary["numeric_field_count"],
            len(final_summary["warnings"]),
        )

        return {
            "status": "ok",
            "message": "Analysis completed.",
            "summary": final_summary,
        }

    def _build_deterministic_summary(
        self,
        tables: list[TableSpec],
        query: str,
    ) -> dict[str, Any]:
        table_summaries: list[dict[str, Any]] = []
        numeric_fields: set[str] = set()
        date_fields: set[str] = set()
        category_fields: set[str] = set()
        warnings: list[str] = []
        field_statistics: dict[str, list[dict[str, Any]]] = {}
        derived_insights: list[str] = []

        for index, table in enumerate(tables, start=1):
            table_name = table.name or f"table_{index}"
            rows = table.rows or table.preview or []
            columns = table.columns or self._discover_columns(rows)
            readable = bool(columns)

            if not readable:
                warnings.append(f"Table '{table_name}' has no readable columns.")
                table_summaries.append(
                    {
                        "table_name": table_name,
                        "row_count": int(table.row_count or len(rows)),
                        "column_count": 0,
                        "readable": False,
                        "numeric_fields": [],
                        "date_fields": [],
                        "category_fields": [],
                        "chart_ready": False,
                        "extraction_mode": getattr(table, "extraction_mode", ""),
                        "confidence": getattr(table, "confidence", 0.0),
                    }
                )
                continue

            table_numeric = list(
                getattr(table, "metrics", []) or getattr(table, "numeric_columns", [])
            )
            table_dates = list(getattr(table, "date_columns", []))
            table_categories = list(getattr(table, "dimensions", []))

            if not table_numeric:
                table_numeric = self._numeric_fields(table, rows, columns)

            if not table_dates:
                table_dates = self._date_fields(rows, columns)

            if not table_categories:
                table_categories = [
                    column
                    for column in columns
                    if column not in table_numeric and column not in table_dates
                ]

            numeric_fields.update(table_numeric)
            date_fields.update(table_dates)
            category_fields.update(table_categories)

            if getattr(table, "chart_ready", False):
                derived_insights.append(
                    f"Table '{table_name}' is chart-ready with metrics {table_numeric} and dimensions {table_categories}."
                )

            if rows:
                derived_insights.extend(
                    self._build_table_level_insights(
                        table_name=table_name,
                        rows=rows,
                        columns=columns,
                        numeric_fields=table_numeric,
                        date_fields=table_dates,
                        category_fields=table_categories,
                    )
                )

            for field in table_numeric:
                stats = self._compute_numeric_stats(rows, field)
                if stats:
                    field_statistics.setdefault(field, []).append(
                        {
                            "table": table_name,
                            **stats,
                        }
                    )
                    derived_insights.extend(
                        self._build_business_insights(
                            table_name=table_name,
                            field=field,
                            stats=stats,
                        )
                    )

            table_summaries.append(
                {
                    "table_name": table_name,
                    "row_count": int(table.row_count or len(rows)),
                    "column_count": len(columns),
                    "readable": True,
                    "numeric_fields": table_numeric,
                    "date_fields": table_dates,
                    "category_fields": table_categories,
                    "chart_ready": getattr(table, "chart_ready", False),
                    "extraction_mode": getattr(table, "extraction_mode", ""),
                    "confidence": getattr(table, "confidence", 0.0),
                }
            )

        key_metrics = self._build_key_metrics(sorted(numeric_fields), field_statistics)

        chart_candidates = self._chart_candidates(
            numeric_fields=sorted(numeric_fields),
            date_fields=sorted(date_fields),
            category_fields=sorted(category_fields),
        )

        derived_insights.extend(
            self._build_dataset_level_insights(
                table_summaries=table_summaries,
                numeric_fields=sorted(numeric_fields),
                date_fields=sorted(date_fields),
                category_fields=sorted(category_fields),
                key_metrics=key_metrics,
            )
        )

        if not numeric_fields:
            warnings.append("No numeric fields detected; metric summarization is limited.")

        if not date_fields:
            warnings.append("No date-like fields detected; time-series trend analysis may be limited.")

        if not category_fields:
            warnings.append("No category-like fields detected; segmentation analysis may be limited.")

        return {
            "query": query,
            "table_count": len(tables),
            "readable_table_count": sum(1 for item in table_summaries if item["readable"]),
            "numeric_field_count": len(numeric_fields),
            "numeric_fields": sorted(numeric_fields),
            "date_fields": sorted(date_fields),
            "category_fields": sorted(category_fields),
            "key_metrics": key_metrics,
            "field_statistics": field_statistics,
            "derived_insights": self._dedupe_strings(derived_insights, limit=25),
            "chart_candidates": chart_candidates,
            "warnings": self._dedupe_strings(warnings, limit=10),
            "table_summaries": table_summaries,
        }

    def _refine_with_prompt(
        self,
        query: str,
        tables: list[TableSpec],
        deterministic_summary: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Uses ANALYSIS_PROMPT to normalize/refine deterministic summary.
        If LLM fails or returns invalid JSON, falls back to deterministic summary.
        """
        llm_payload = {
            "query": query,
            "tables": [
                {
                    "name": table.name,
                    "row_count": table.row_count,
                    "columns": table.columns,
                    "numeric_columns": getattr(table, "numeric_columns", []),
                    "preview": (table.preview or table.rows or [])[:5],
                }
                for table in tables
            ],
            "deterministic_summary": deterministic_summary,
        }

        try:
            raw_response = self._call_llm_analysis(llm_payload)
            parsed = self._parse_llm_json(raw_response)

            if not isinstance(parsed, dict):
                logger.warning("Analysis LLM returned non-dict response. Using deterministic fallback.")
                return {}

            return parsed

        except Exception as exc:
            logger.warning("Analysis prompt refinement failed. Using deterministic fallback. error=%s", exc)
            return {}

    def _call_llm_analysis(self, llm_payload: dict[str, Any]) -> str:
        """
        Adjust only this method if your LLMService method signature is different.
        """
        message = (
            f"{ANALYSIS_PROMPT}\n\n"
            "Input payload:\n"
            f"{json.dumps(llm_payload, ensure_ascii=False, indent=2)}\n\n"
            "Return only valid JSON."
        )

        if hasattr(self.llm_service, "generate"):
            return self.llm_service.generate(message)

        if hasattr(self.llm_service, "generate_text"):
            return self.llm_service.generate_text(message)

        if hasattr(self.llm_service, "invoke"):
            return self.llm_service.invoke(message)

        if hasattr(self.llm_service, "run"):
            return self.llm_service.run(message)

        raise AttributeError(
            "LLMService has no supported method. Expected one of: generate, generate_text, invoke, run"
        )

    def _merge_summary(self, base: dict[str, Any], refined: dict[str, Any]) -> dict[str, Any]:
        """
        Safe merge:
        - Keep deterministic structure as source of truth
        - Allow LLM to refine selected summary fields only
        """
        if not refined:
            return base

        merged = dict(base)

        allowed_keys = {
            "table_count",
            "readable_table_count",
            "numeric_field_count",
            "numeric_fields",
            "date_fields",
            "category_fields",
            "key_metrics",
            "chart_candidates",
            "warnings",
            "table_summaries",
        }

        for key in allowed_keys:
            value = refined.get(key)
            if value is not None:
                merged[key] = value

        merged["query"] = base.get("query", "")
        merged["field_statistics"] = base.get("field_statistics", {})
        merged["derived_insights"] = base.get("derived_insights", [])

        return merged

    def _build_key_metrics(
        self,
        numeric_fields: list[str],
        field_statistics: dict[str, list[dict[str, Any]]],
    ) -> list[dict[str, Any]]:
        key_metrics: list[dict[str, Any]] = []

        for metric in numeric_fields:
            metric_entries = field_statistics.get(metric, [])

            counts = [item["count"] for item in metric_entries if isinstance(item.get("count"), int)]
            sums = [item["sum"] for item in metric_entries if isinstance(item.get("sum"), (int, float))]
            mins = [item["min"] for item in metric_entries if isinstance(item.get("min"), (int, float))]
            maxs = [item["max"] for item in metric_entries if isinstance(item.get("max"), (int, float))]

            total_count = sum(counts) if counts else 0
            total_sum = round(sum(sums), 4) if sums else 0

            key_metrics.append(
                {
                    "field": metric,
                    "aggregation": "sum",
                    "statistics": {
                        "table_count": len(metric_entries),
                        "count": total_count,
                        "sum": total_sum,
                        "min": min(mins) if mins else None,
                        "max": max(maxs) if maxs else None,
                        "avg": round(total_sum / total_count, 4) if total_count > 0 else None,
                    },
                }
            )

        return key_metrics

    def _extract_tables(self, payload: dict[str, Any]) -> list[TableSpec]:
        raw_tables = payload.get("tables", [])
        tables: list[TableSpec] = []

        for item in raw_tables:
            if isinstance(item, TableSpec):
                tables.append(item)
            elif isinstance(item, dict):
                tables.append(TableSpec(**item))

        return tables

    @staticmethod
    def _empty_summary(query: str = "", warnings: list[str] | None = None) -> dict[str, Any]:
        return {
            "query": query,
            "table_count": 0,
            "readable_table_count": 0,
            "numeric_field_count": 0,
            "numeric_fields": [],
            "date_fields": [],
            "category_fields": [],
            "key_metrics": [],
            "field_statistics": {},
            "derived_insights": [],
            "chart_candidates": [],
            "warnings": warnings or [],
            "table_summaries": [],
        }

    @staticmethod
    def _discover_columns(rows: Iterable[dict[str, Any]]) -> list[str]:
        for row in rows:
            if isinstance(row, dict):
                return [str(key) for key in row.keys()]
        return []

    @staticmethod
    def _numeric_fields(table: TableSpec, rows: list[dict[str, Any]], columns: list[str]) -> list[str]:
        if getattr(table, "numeric_columns", None):
            return [column for column in table.numeric_columns if column in columns]

        detected: list[str] = []
        for column in columns:
            values = [row.get(column) for row in rows if isinstance(row, dict)]
            if AnalysisAgent._is_numeric_series(values):
                detected.append(column)

        return detected

    @staticmethod
    def _compute_numeric_stats(rows: list[dict[str, Any]], field: str) -> dict[str, Any]:
        values: list[float] = []

        for row in rows:
            if not isinstance(row, dict):
                continue

            raw = row.get(field)
            if raw is None or str(raw).strip() == "":
                continue

            try:
                values.append(float(str(raw).replace(",", "")))
            except (TypeError, ValueError):
                continue

        if not values:
            return {}

        total = round(sum(values), 4)

        return {
            "count": len(values),
            "sum": total,
            "min": min(values),
            "max": max(values),
            "avg": round(total / len(values), 4),
        }

    @staticmethod
    def _is_numeric_series(values: list[Any]) -> bool:
        non_null = [value for value in values if value is not None and str(value).strip() != ""]
        if not non_null:
            return False

        numeric_like = 0
        for value in non_null:
            if isinstance(value, bool):
                continue
            if isinstance(value, (int, float)):
                numeric_like += 1
                continue
            try:
                float(str(value).replace(",", ""))
                numeric_like += 1
            except (TypeError, ValueError):
                continue

        return numeric_like > 0 and (numeric_like / len(non_null)) >= 0.8

    @staticmethod
    def _date_fields(rows: list[dict[str, Any]], columns: list[str]) -> list[str]:
        candidates: list[str] = []

        for column in columns:
            lower_name = column.lower()

            if any(token in lower_name for token in ("date", "time", "month", "year")):
                candidates.append(column)
                continue

            sample_values = [row.get(column) for row in rows[:10] if isinstance(row, dict)]
            non_null = [value for value in sample_values if value is not None and str(value).strip() != ""]

            if len(non_null) >= 2 and all(AnalysisAgent._looks_like_date(value) for value in non_null):
                candidates.append(column)

        return candidates

    @staticmethod
    def _looks_like_date(value: Any) -> bool:
        if not isinstance(value, str):
            return False

        value = value.strip()
        if not value:
            return False

        formats = (
            "%Y-%m-%d",
            "%d-%m-%Y",
            "%m-%d-%Y",
            "%Y/%m/%d",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%Y-%m",
            "%m/%Y",
            "%b %Y",
            "%B %Y",
        )

        for fmt in formats:
            try:
                datetime.strptime(value, fmt)
                return True
            except ValueError:
                continue

        return False

    @staticmethod
    def _chart_candidates(
        numeric_fields: list[str],
        date_fields: list[str],
        category_fields: list[str],
    ) -> list[dict[str, str]]:
        numeric_fields = [
            field for field in numeric_fields
            if not field.lower().endswith("_id") and field.lower() != "id"
        ]
        if not numeric_fields:
            return []

        candidates: list[dict[str, str]] = []

        for num in numeric_fields[:3]:
            for date in date_fields[:2]:
                candidates.append(
                    {
                        "type": "line",
                        "x": date,
                        "y": num,
                        "reason": "Time-like field with numeric metric.",
                    }
                )

        for num in numeric_fields[:3]:
            for cat in category_fields[:2]:
                candidates.append(
                    {
                        "type": "bar",
                        "x": cat,
                        "y": num,
                        "reason": "Category grouping with numeric metric.",
                    }
                )
                candidates.append(
                    {
                        "type": "pie",
                        "category": cat,
                        "value": num,
                        "reason": "Single metric distributed across categories.",
                    }
                )

        return candidates

    def _build_business_insights(
        self,
        table_name: str,
        field: str,
        stats: dict[str, Any],
    ) -> list[str]:
        insights: list[str] = []

        min_v = stats.get("min")
        max_v = stats.get("max")
        avg_v = stats.get("avg")
        count_v = stats.get("count")
        sum_v = stats.get("sum")

        if min_v is not None and max_v is not None:
            spread = max_v - min_v
            if spread > 0:
                insights.append(
                    f"In '{table_name}', the metric '{field}' ranges from {min_v} to {max_v}, indicating variability across the available records."
                )

        if avg_v is not None and max_v is not None and max_v != 0:
            if avg_v < (max_v * 0.5):
                insights.append(
                    f"In '{table_name}', the average value of '{field}' ({avg_v}) is notably lower than the peak ({max_v}), which may indicate concentration in a smaller subset of records."
                )

        if min_v is not None and avg_v is not None and avg_v != 0:
            if min_v > 0 and min_v > (avg_v * 0.8):
                insights.append(
                    f"In '{table_name}', the metric '{field}' remains relatively consistent because the minimum ({min_v}) stays close to the average ({avg_v})."
                )

        if count_v is not None and count_v > 0 and sum_v is not None:
            insights.append(
                f"In '{table_name}', the metric '{field}' is available for {count_v} records with an aggregate value of {sum_v}."
            )

        if max_v is not None and max_v > 1000:
            insights.append(
                f"In '{table_name}', the metric '{field}' reaches high values up to {max_v}, suggesting meaningful scale in at least part of the dataset."
            )

        return insights

    def _build_table_level_insights(
        self,
        table_name: str,
        rows: list[dict[str, Any]],
        columns: list[str],
        numeric_fields: list[str],
        date_fields: list[str],
        category_fields: list[str],
    ) -> list[str]:
        insights: list[str] = []

        row_count = len(rows)
        column_count = len(columns)

        insights.append(
            f"Table '{table_name}' contains approximately {row_count} rows across {column_count} columns."
        )

        if numeric_fields:
            insights.append(
                f"Table '{table_name}' supports quantitative analysis through numeric fields such as {numeric_fields[:3]}."
            )

        if category_fields:
            insights.append(
                f"Table '{table_name}' includes categorical dimensions such as {category_fields[:3]}, which can support grouped comparisons."
            )

        if date_fields:
            insights.append(
                f"Table '{table_name}' contains time-like fields such as {date_fields[:3]}, enabling trend-based analysis."
            )

        if not numeric_fields and category_fields:
            insights.append(
                f"Table '{table_name}' appears more descriptive than metric-heavy because it contains categories but no clearly detected numeric measures."
            )

        return insights

    def _build_dataset_level_insights(
        self,
        table_summaries: list[dict[str, Any]],
        numeric_fields: list[str],
        date_fields: list[str],
        category_fields: list[str],
        key_metrics: list[dict[str, Any]],
    ) -> list[str]:
        insights: list[str] = []

        if not table_summaries:
            return insights

        total_rows = sum(int(item.get("row_count", 0) or 0) for item in table_summaries)
        readable_tables = sum(1 for item in table_summaries if item.get("readable"))

        insights.append(
            f"The dataset includes {len(table_summaries)} table(s), of which {readable_tables} are readable, with roughly {total_rows} total rows available for analysis."
        )

        if numeric_fields:
            insights.append(
                f"Key measurable fields in the dataset include {numeric_fields[:5]}, which form the basis for metric-driven reporting."
            )

        if category_fields:
            insights.append(
                f"Category-style fields such as {category_fields[:5]} can be used to segment the data and compare performance across groups."
            )

        if date_fields:
            insights.append(
                f"Date-related fields such as {date_fields[:5]} make it possible to examine changes over time."
            )

        if key_metrics:
            top_metric_names = [item.get("field") for item in key_metrics[:3] if item.get("field")]
            if top_metric_names:
                insights.append(
                    f"The most prominent numeric measures detected include {top_metric_names}, which are likely to be central to the report narrative."
                )

        if not numeric_fields and not date_fields:
            insights.append(
                "The available data is primarily descriptive, so the final report may focus more on structure and distribution than on quantitative trends."
            )

        return insights

    @staticmethod
    def _dedupe_strings(items: list[str], limit: int = 20) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()

        for item in items:
            text = str(item).strip()
            if not text:
                continue
            if text in seen:
                continue
            seen.add(text)
            cleaned.append(text)

        return cleaned[:limit]

    @staticmethod
    def _parse_llm_json(raw_response: Any) -> dict[str, Any]:
        if isinstance(raw_response, dict):
            return raw_response

        if not isinstance(raw_response, str):
            return {}

        text = raw_response.strip()

        if text.startswith("```json"):
            text = text.removeprefix("```json").removesuffix("```").strip()
        elif text.startswith("```"):
            text = text.removeprefix("```").removesuffix("```").strip()

        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            logger.warning("Failed to parse LLM JSON response.")
            return {}