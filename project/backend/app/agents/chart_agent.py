from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from app.prompts.chart_prompt import build_chart_prompt
from app.schemas.chart_schema import ChartPlanResult, ChartSpec
from app.services.chart_service import ChartService
from app.services.llm_service import LLMService


class ChartAgent:
    def __init__(
        self,
        chart_service: ChartService | None = None,
        llm_service: LLMService | None = None,
    ) -> None:
        self.chart_service = chart_service or ChartService()
        self.llm_service = llm_service or LLMService()

    def run(self, payload: dict[str, Any]) -> list[ChartSpec]:
        if not isinstance(payload, dict) or not payload:
            return []

        query = str(payload.get("query", "")).strip()
        analysis = payload.get("analysis") or payload.get("analysis_output") or {}
        tables = payload.get("tables", []) or []

        safe_tables: list[dict[str, Any]] = []
        for table in tables:
            if hasattr(table, "model_dump"):
                safe_tables.append(table.model_dump())
            elif isinstance(table, dict):
                safe_tables.append(table)

        payload["tables"] = safe_tables
        tables = safe_tables

        if not isinstance(analysis, dict) or not tables:
            return []

        if analysis.get("status") == "no_data":
            return []

        existing_plans = payload.get("chart_plans") or []
        requested_chart_count = payload.get("requested_chart_count")

        if not existing_plans:
            analysis_summary = json.dumps(
                analysis.get("summary", analysis),
                ensure_ascii=False,
                default=str,
            )

            table_summary = json.dumps(
                [
                    {
                        "name": t.get("name"),
                        "columns": t.get("columns"),
                        "metrics": t.get("metrics"),
                        "dimensions": t.get("dimensions"),
                        "date_columns": t.get("date_columns"),
                        "rows": (t.get("rows") or t.get("preview") or [])[:20],
                    }
                    for t in tables
                    if isinstance(t, dict)
                ],
                ensure_ascii=False,
                default=str,
            )

            prompt = build_chart_prompt(
                user_query=query,
                analysis_summary=analysis_summary,
                table_summary=table_summary,
            )

            llm_output = self._call_llm(prompt)
            plan_result = self._parse_llm_json(llm_output)

            llm_chart_count = self._normalize_chart_count(
                getattr(plan_result, "chart_count", None)
            )

            validated_plans = self._validate_and_normalize_plans(
                [plan.model_dump() for plan in plan_result.plans],
                tables=tables,
            )

            if requested_chart_count is None:
                requested_chart_count = llm_chart_count

            if plan_result.status == "no_intent":
                payload["requested_chart_count"] = 0
                payload["chart_plans"] = []
                return []

            if requested_chart_count is None:
                requested_chart_count = 1 if self._has_chart_intent(query) else 0

            requested_chart_count = self._normalize_chart_count(requested_chart_count)

            if requested_chart_count == 0:
                payload["requested_chart_count"] = 0
                payload["chart_plans"] = []
                return []

            if not validated_plans:
                validated_plans = self._build_fallback_plans(
                    tables=tables,
                    requested_chart_count=requested_chart_count,
                    query=query,
                )

            payload["requested_chart_count"] = requested_chart_count
            payload["chart_plans"] = validated_plans[:requested_chart_count]

        print("\n===== CHART DEBUG START =====")
        print("REQUESTED CHART COUNT:", payload.get("requested_chart_count"))
        print("CHART INPUT TABLE COUNT:", len(payload.get("tables", []) or []))
        print("CHART PLAN COUNT:", len(payload.get("chart_plans", []) or []))

        for i, t in enumerate(payload.get("tables", []) or [], start=1):
            print(f"\nTABLE {i}")
            print("NAME:", t.get("name"))
            print("COLUMNS:", t.get("columns"))
            print("ROWS COUNT:", len(t.get("rows") or t.get("preview") or []))
            print("FIRST ROW:", (t.get("rows") or t.get("preview") or [None])[0])

        for i, p in enumerate(payload.get("chart_plans", []) or [], start=1):
            print(f"\nPLAN {i}: {p}")

        print("===== CHART DEBUG END =====\n")

        result = self.chart_service.generate_charts(payload)

        safe_charts: list[ChartSpec] = []
        for item in result:
            if isinstance(item, ChartSpec):
                safe_charts.append(item)
            elif isinstance(item, dict):
                try:
                    safe_charts.append(ChartSpec(**item))
                except Exception:
                    continue

        requested_chart_count = self._normalize_chart_count(
            payload.get("requested_chart_count")
        )
        return safe_charts[:requested_chart_count]

    def _call_llm(self, prompt: str) -> str:
        try:
            if hasattr(self.llm_service, "generate_json"):
                return self.llm_service.generate_json(prompt)
            if hasattr(self.llm_service, "generate"):
                return self.llm_service.generate(prompt)
            if hasattr(self.llm_service, "generate_text"):
                return self.llm_service.generate_text(prompt)
            if hasattr(self.llm_service, "invoke"):
                return self.llm_service.invoke(prompt)
            if hasattr(self.llm_service, "run"):
                return self.llm_service.run(prompt)
        except Exception:
            pass

        return '{"status":"no_intent","chart_count":0,"plans":[],"reason":"LLM unavailable"}'

    def _parse_llm_json(self, text: str) -> ChartPlanResult:
        fallback = ChartPlanResult(
            status="no_intent",
            chart_count=0,
            plans=[],
            reason="Could not parse chart plans.",
        )

        if not isinstance(text, str):
            return fallback

        cleaned = text.strip()
        if not cleaned:
            return fallback

        try:
            if cleaned.startswith("```json"):
                cleaned = cleaned.removeprefix("```json").removesuffix("```").strip()
            elif cleaned.startswith("```"):
                cleaned = cleaned.removeprefix("```").removesuffix("```").strip()

            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return ChartPlanResult(**parsed)
        except Exception:
            pass

        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return fallback

        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict):
                return ChartPlanResult(**parsed)
        except Exception:
            return fallback

        return fallback

    def _normalize_chart_count(self, value: Any) -> int:
        try:
            count = int(value)
        except Exception:
            count = 0

        return max(0, min(count, 4))

    def _has_chart_intent(self, query: str) -> bool:
        text = str(query or "").strip().lower()
        if not text:
            return False

        chart_keywords = [
            "chart",
            "charts",
            "graph",
            "graphs",
            "plot",
            "plots",
            "visual",
            "visualize",
            "visualization",
            "trend",
            "distribution",
            "compare",
            "comparison",
            "breakdown",
            "report with charts",
        ]
        return any(word in text for word in chart_keywords)

    def _validate_and_normalize_plans(
        self,
        plans: list[dict[str, Any]],
        tables: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        valid_plans: list[dict[str, Any]] = []
        seen_signatures: set[tuple[str, str, str, str, str]] = set()

        table_map: dict[str, dict[str, Any]] = {}
        for table in tables:
            if not isinstance(table, dict):
                continue
            name = str(table.get("name") or "").strip()
            if name:
                table_map[name] = table

        for plan in plans:
            if not isinstance(plan, dict):
                continue

            chart_type = str(plan.get("chart_type") or "").strip().lower()
            table_name = str(plan.get("table_name") or "").strip()
            x_field = str(plan.get("x_field") or "").strip()
            metric = str(plan.get("metric") or "").strip()
            aggregation = str(plan.get("aggregation") or "").strip().lower()
            title = str(plan.get("title") or "").strip()

            if chart_type not in {"bar", "line", "pie"}:
                continue

            if aggregation not in {"count", "sum", "avg"}:
                continue

            table = table_map.get(table_name)
            if not table:
                continue

            rows = table.get("rows") or table.get("preview") or []
            columns = table.get("columns") or (
                list(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
            )

            if x_field not in columns:
                continue

            if metric != "count" and metric not in columns:
                continue

            if self._is_identifier_column(x_field, rows):
                better_x = self._find_better_x_field(table, exclude={x_field})
                if better_x:
                    x_field = better_x
                else:
                    continue

            if metric != "count":
                if self._is_identifier_column(metric, rows):
                    continue
                if aggregation in {"sum", "avg"} and not self._is_probable_numeric_column(metric, rows):
                    continue

            if chart_type == "line" and not self._is_date_column(x_field, rows):
                better_date = self._find_best_date_field(table)
                if better_date:
                    x_field = better_date

            signature = (chart_type, table_name, x_field, metric, aggregation)
            if signature in seen_signatures:
                continue

            seen_signatures.add(signature)

            valid_plans.append(
                {
                    "chart_type": chart_type,
                    "table_name": table_name,
                    "x_field": x_field,
                    "metric": metric,
                    "aggregation": aggregation,
                    "title": title or self._default_title(chart_type, x_field, metric, aggregation),
                }
            )

        return valid_plans

    def _build_fallback_plans(
        self,
        tables: list[dict[str, Any]],
        requested_chart_count: int,
        query: str,
    ) -> list[dict[str, Any]]:
        fallback_plans: list[dict[str, Any]] = []
        seen_signatures: set[tuple[str, str, str, str, str]] = set()
        text = str(query or "").lower()

        for table in tables:
            if not isinstance(table, dict):
                continue

            table_name = str(table.get("name") or "table_1")
            rows = table.get("rows") or table.get("preview") or []
            columns = table.get("columns") or (
                list(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
            )

            if not rows or not columns:
                continue

            date_columns = [col for col in columns if self._is_date_column(col, rows)]
            numeric_columns = [
                col for col in columns
                if self._is_probable_numeric_column(col, rows)
                and not self._is_identifier_column(col, rows)
            ]
            dimension_columns = [
                col for col in columns
                if not self._is_identifier_column(col, rows)
                and not self._is_date_column(col, rows)
                and not self._is_probable_numeric_column(col, rows)
            ]

            dimension_columns = self._rank_dimension_columns(dimension_columns)

            prefers_trend = any(
                token in text
                for token in ["trend", "over time", "timeline", "growth", "monthly", "yearly", "date wise", "time wise"]
            )
            prefers_distribution = any(
                token in text
                for token in ["distribution", "breakdown", "share", "proportion"]
            )
            prefers_comparison = any(
                token in text
                for token in ["compare", "comparison", "top", "by", "across"]
            )

            candidates: list[dict[str, Any]] = []

            if date_columns:
                date_col = date_columns[0]
                metric = numeric_columns[0] if numeric_columns else "count"
                aggregation = "sum" if metric != "count" else "count"
                candidates.append(
                    {
                        "chart_type": "line",
                        "table_name": table_name,
                        "x_field": date_col,
                        "metric": metric,
                        "aggregation": aggregation,
                        "title": self._default_title("line", date_col, metric, aggregation),
                    }
                )

            for col in dimension_columns[:4]:
                metric = numeric_columns[0] if numeric_columns and prefers_comparison else "count"
                aggregation = "sum" if metric != "count" else "count"
                candidates.append(
                    {
                        "chart_type": "bar",
                        "table_name": table_name,
                        "x_field": col,
                        "metric": metric,
                        "aggregation": aggregation,
                        "title": self._default_title("bar", col, metric, aggregation),
                    }
                )

            if prefers_distribution and dimension_columns:
                small_dim = self._pick_small_category_dimension(dimension_columns, rows)
                if small_dim:
                    candidates.append(
                        {
                            "chart_type": "pie",
                            "table_name": table_name,
                            "x_field": small_dim,
                            "metric": "count",
                            "aggregation": "count",
                            "title": self._default_title("pie", small_dim, "count", "count"),
                        }
                    )

            ordered_candidates = []
            if prefers_trend:
                ordered_candidates.extend([c for c in candidates if c["chart_type"] == "line"])
                ordered_candidates.extend([c for c in candidates if c["chart_type"] == "bar"])
                ordered_candidates.extend([c for c in candidates if c["chart_type"] == "pie"])
            elif prefers_distribution:
                ordered_candidates.extend([c for c in candidates if c["chart_type"] == "pie"])
                ordered_candidates.extend([c for c in candidates if c["chart_type"] == "bar"])
                ordered_candidates.extend([c for c in candidates if c["chart_type"] == "line"])
            else:
                ordered_candidates = candidates

            for candidate in ordered_candidates:
                signature = (
                    candidate["chart_type"],
                    candidate["table_name"],
                    candidate["x_field"],
                    candidate["metric"],
                    candidate["aggregation"],
                )
                if signature in seen_signatures:
                    continue

                seen_signatures.add(signature)
                fallback_plans.append(candidate)

                if len(fallback_plans) >= requested_chart_count:
                    return fallback_plans[:requested_chart_count]

        return fallback_plans[:requested_chart_count]

    def _find_better_x_field(
        self,
        table: dict[str, Any],
        exclude: set[str] | None = None,
    ) -> str | None:
        exclude = exclude or set()
        rows = table.get("rows") or table.get("preview") or []
        columns = table.get("columns") or (
            list(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
        )

        date_columns = [
            col for col in columns
            if col not in exclude and self._is_date_column(col, rows)
        ]
        if date_columns:
            return date_columns[0]

        dimensions = [
            col for col in columns
            if col not in exclude
            and not self._is_identifier_column(col, rows)
            and not self._is_probable_numeric_column(col, rows)
            and not self._is_date_column(col, rows)
        ]
        ranked = self._rank_dimension_columns(dimensions)
        return ranked[0] if ranked else None

    def _find_best_date_field(self, table: dict[str, Any]) -> str | None:
        rows = table.get("rows") or table.get("preview") or []
        columns = table.get("columns") or (
            list(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
        )
        for col in columns:
            if self._is_date_column(col, rows):
                return col
        return None

    def _pick_small_category_dimension(
        self,
        columns: list[str],
        rows: list[dict[str, Any]],
    ) -> str | None:
        best_col = None
        best_unique = None

        for col in columns:
            values = [row.get(col) for row in rows if isinstance(row, dict) and row.get(col) not in (None, "")]
            unique_count = len(set(map(str, values)))
            if 2 <= unique_count <= 6:
                if best_unique is None or unique_count < best_unique:
                    best_col = col
                    best_unique = unique_count

        return best_col

    def _default_title(
        self,
        chart_type: str,
        x_field: str,
        metric: str,
        aggregation: str,
    ) -> str:
        x_label = self._pretty_label(x_field)

        if metric == "count":
            if chart_type == "line":
                return f"Record Count Over {x_label}"
            if chart_type == "pie":
                return f"Share by {x_label}"
            return f"Distribution by {x_label}"

        metric_label = self._pretty_label(metric)
        agg_label = aggregation.upper()

        if chart_type == "line":
            return f"{agg_label} {metric_label} Over {x_label}"
        if chart_type == "pie":
            return f"{agg_label} {metric_label} Share by {x_label}"
        return f"{agg_label} {metric_label} by {x_label}"

    def _rank_dimension_columns(self, columns: list[str]) -> list[str]:
        priority = {
            "region": 1,
            "state": 2,
            "city": 3,
            "retailer": 4,
            "category": 5,
            "segment": 6,
            "product": 7,
            "department": 8,
            "type": 9,
            "status": 10,
        }

        def score(col: str) -> tuple[int, str]:
            normalized = str(col).strip().lower()
            return (priority.get(normalized, 100), normalized)

        return sorted(columns, key=score)

    def _is_identifier_column(self, column: str, rows: list[dict[str, Any]]) -> bool:
        name = str(column or "").strip().lower()
        weak_tokens = ("_id", " id", "identifier", "code", "zip", "postal", "phone")

        if name == "id" or any(token in name for token in weak_tokens):
            return True

        values = [row.get(column) for row in rows if isinstance(row, dict)]
        clean_values = [str(v).strip() for v in values if v not in (None, "")]
        if not clean_values:
            return False

        unique_ratio = len(set(clean_values)) / max(len(clean_values), 1)
        return unique_ratio > 0.9

    def _is_probable_numeric_column(self, column: str, rows: list[dict[str, Any]]) -> bool:
        if self._is_identifier_column(column, rows):
            return False

        values = [row.get(column) for row in rows if isinstance(row, dict)]
        numeric_count = 0
        total = 0

        for value in values:
            if value in (None, ""):
                continue
            total += 1
            try:
                float(str(value).replace(",", ""))
                numeric_count += 1
            except Exception:
                pass

        if total == 0:
            return False

        return numeric_count >= max(2, total // 2)

    def _is_date_column(self, column: str, rows: list[dict[str, Any]]) -> bool:
        name = str(column or "").strip().lower()
        if "date" in name or "time" in name or "month" in name or "year" in name:
            return True

        values = [row.get(column) for row in rows if isinstance(row, dict)]
        samples = [str(v).strip() for v in values if v not in (None, "")][:20]

        if not samples:
            return False

        success = 0
        formats = (
            "%d-%m-%Y",
            "%Y-%m-%d",
            "%m-%d-%Y",
            "%d/%m/%Y",
            "%Y/%m/%d",
            "%Y-%m",
            "%Y/%m/%d %H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
        )

        for sample in samples:
            for fmt in formats:
                try:
                    datetime.strptime(sample, fmt)
                    success += 1
                    break
                except Exception:
                    continue

        return success >= max(2, len(samples) // 2)

    def _pretty_label(self, value: str) -> str:
        return str(value or "").replace("_", " ").strip().title()