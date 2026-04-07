from __future__ import annotations

from datetime import datetime
from typing import Any

from app.schemas.chart_schema import ChartSeries, ChartSpec
from app.utils.logger import get_logger


logger = get_logger(__name__)


class ChartService:
    """Query-aware chart generator with safe execution and deterministic filtering."""

    MAX_CATEGORY_FOR_BAR = 20
    MAX_CATEGORY_FOR_PIE = 8
    MAX_CHARTS = 4

    def generate_charts(self, payload: dict[str, Any]) -> list[ChartSpec]:
        if not isinstance(payload, dict):
            return []

        query_filters = payload.get("query_filters") or {}
        tables = payload.get("tables", []) or []
        plans = payload.get("chart_plans", []) or []
        requested_chart_count = self._normalize_requested_chart_count(
            payload.get("requested_chart_count", 3)
        )

        logger.info(
            "ChartService input | tables=%d plans=%d requested=%d filters=%s",
            len(tables),
            len(plans),
            requested_chart_count,
            query_filters,
        )

        if not tables:
            return []

        specs: list[ChartSpec] = []
        used_signatures: set[str] = set()

        for plan in plans[: self.MAX_CHARTS]:
            logger.info("Executing chart plan | plan=%s", plan)

            if not isinstance(plan, dict):
                continue

            chart_type = str(plan.get("chart_type", "bar") or "bar").strip().lower()
            if chart_type not in {"bar", "line", "pie"}:
                chart_type = "bar"

            table_name = str(plan.get("table_name", "") or "").strip()
            x_field = str(plan.get("x_field", "") or "").strip()
            metric = str(plan.get("metric", "count") or "count").strip()
            title = str(plan.get("title", "") or "").strip()

            if self._is_weak_metric_name(metric):
                metric = "count"

            table = next(
                (t for t in tables if isinstance(t, dict) and t.get("name") == table_name),
                None,
            )
            if not table and tables:
                table = tables[0]

            if not isinstance(table, dict):
                continue

            raw_rows = table.get("rows") or table.get("preview") or []
            filtered_rows = self._apply_query_filters(raw_rows, query_filters)

            if not filtered_rows:
                logger.warning(
                    "Skipping plan because no rows remain after filtering | table=%s filters=%s",
                    table.get("name"),
                    query_filters,
                )
                continue

            columns = table.get("columns") or (
                list(filtered_rows[0].keys()) if filtered_rows and isinstance(filtered_rows[0], dict) else []
            )

            if not columns:
                logger.warning(
                    "Skipping plan due to missing columns | table=%s",
                    table.get("name"),
                )
                continue

            selection = self._resolve_fields(
                table_name=str(table.get("name") or "table_1"),
                rows=filtered_rows,
                columns=columns,
                x_field=x_field,
                metric=metric,
                chart_type=chart_type,
            )
            logger.info("Resolved selection | selection=%s", selection)

            if not selection:
                continue

            table_id, records, resolved_x, resolved_y = selection

            if chart_type == "pie":
                grouped = self._group(records, resolved_x, resolved_y)
                if len(grouped) > self.MAX_CATEGORY_FOR_PIE:
                    logger.warning(
                        "Skipping pie plan due to too many categories | x=%s categories=%d",
                        resolved_x,
                        len(grouped),
                    )
                    continue

            signature = f"{chart_type}:{table_id}:{resolved_x}:{resolved_y}"
            if signature in used_signatures:
                continue
            used_signatures.add(signature)

            safe_title = self._build_safe_title(
                requested_title=title,
                chart_type=chart_type,
                x=resolved_x,
                y=resolved_y,
            )

            spec = self._build_chart_spec(
                chart_type=chart_type,
                table=table_id,
                x=resolved_x,
                y=resolved_y,
                records=records,
                title=safe_title,
            )

            logger.info(
                "Generated chart spec | type=%s title=%s success=%s",
                chart_type,
                safe_title,
                bool(spec),
            )

            if spec:
                specs.append(spec)

            if len(specs) >= requested_chart_count:
                return specs[:requested_chart_count]

        # IMPORTANT:
        # If filters are present and no charts were generated, do NOT fallback to unrelated full-data charts.
        if specs:
            return specs[:requested_chart_count]

        if query_filters:
            logger.warning("No charts generated after query-aware filtering. Returning empty result.")
            return []

        logger.warning("No planned charts generated. Using deterministic fallback without filters.")
        fallback_specs = self._build_fallback_charts(
            tables=tables,
            requested_chart_count=requested_chart_count,
        )

        for spec in fallback_specs:
            signature = self._chart_signature(spec)
            if signature in used_signatures:
                continue
            used_signatures.add(signature)
            specs.append(spec)
            if len(specs) >= requested_chart_count:
                break

        return specs[:requested_chart_count]

    def _build_fallback_charts(
        self,
        tables: list[dict[str, Any]],
        requested_chart_count: int,
    ) -> list[ChartSpec]:
        specs: list[ChartSpec] = []
        used_signatures: set[str] = set()

        for table_index, table in enumerate(tables, start=1):
            if not isinstance(table, dict):
                continue

            table_name = str(table.get("name") or f"table_{table_index}")
            rows = table.get("rows") or table.get("preview") or []
            columns = table.get("columns") or (
                list(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
            )

            if not rows or not columns:
                continue

            date_columns = [col for col in columns if self._is_date_like_column(col, rows)]

            dimension_columns = [
                col
                for col in columns
                if not self._is_weak_metric_name(col)
                and not self._is_date_like_column(col, rows)
                and not self._is_probable_numeric_measure(col, rows)
            ]
            dimension_columns = self._rank_dimension_columns(dimension_columns)

            for col in date_columns[:1]:
                signature = f"line:{table_name}:{col}:__count__"
                if signature in used_signatures:
                    continue

                spec = self._line_chart(
                    table=table_name,
                    x=col,
                    y="__count__",
                    records=rows,
                    title=f"Count Over {self._pretty_label(col)}",
                )
                if spec:
                    specs.append(spec)
                    used_signatures.add(signature)

                if len(specs) >= requested_chart_count:
                    return specs[:requested_chart_count]

            for col in dimension_columns:
                signature = f"bar:{table_name}:{col}:__count__"
                if signature in used_signatures:
                    continue

                spec = self._bar_chart(
                    table=table_name,
                    x=col,
                    y="__count__",
                    records=rows,
                    title=f"Count by {self._pretty_label(col)}",
                )
                if spec:
                    specs.append(spec)
                    used_signatures.add(signature)

                if len(specs) >= requested_chart_count:
                    return specs[:requested_chart_count]

            for col in dimension_columns:
                grouped = self._group(rows, col, "__count__")
                if not (2 <= len(grouped) <= self.MAX_CATEGORY_FOR_PIE):
                    continue

                signature = f"pie:{table_name}:{col}:__count__"
                if signature in used_signatures:
                    continue

                spec = self._pie_chart(
                    table=table_name,
                    x=col,
                    y="__count__",
                    records=rows,
                    title=f"Distribution by {self._pretty_label(col)}",
                )
                if spec:
                    specs.append(spec)
                    used_signatures.add(signature)

                if len(specs) >= requested_chart_count:
                    return specs[:requested_chart_count]

            if specs:
                break

        return specs[:requested_chart_count]

    def _build_chart_spec(
        self,
        chart_type: str,
        table: str,
        x: str,
        y: str,
        records: list[dict[str, Any]],
        title: str,
    ) -> ChartSpec | None:
        try:
            if chart_type == "line":
                return self._line_chart(table, x, y, records, title)
            if chart_type == "pie":
                return self._pie_chart(table, x, y, records, title)
            return self._bar_chart(table, x, y, records, title)
        except Exception as exc:
            logger.warning(
                "Chart generation failed | chart_type=%s x=%s y=%s error=%s",
                chart_type,
                x,
                y,
                exc,
            )
            return None

    def _resolve_fields(
        self,
        table_name: str,
        rows: list[dict[str, Any]],
        columns: list[str],
        x_field: str,
        metric: str,
        chart_type: str,
    ) -> tuple[str, list[dict[str, Any]], str, str] | None:
        if not rows or not columns:
            return None

        metric = str(metric or "").strip()
        if self._is_weak_metric_name(metric):
            metric = "count"

        if metric.lower() == "count":
            y_match = "__count__"
        else:
            y_match = self._find_exact_or_normalized_column(columns, metric)
            if not y_match:
                return None

        candidate_x_fields = self._build_candidate_x_fields(
            columns=columns,
            rows=rows,
            requested_x_field=x_field,
            y_match=y_match,
            chart_type=chart_type,
        )

        logger.info("Candidate x fields | requested=%s candidates=%s", x_field, candidate_x_fields)

        for candidate_x in candidate_x_fields:
            grouped = self._group(rows, candidate_x, y_match)

            if chart_type in {"bar", "line"} and len(grouped) >= 2:
                return (
                    table_name,
                    rows,
                    candidate_x,
                    y_match,
                )

            if chart_type == "pie" and 2 <= len(grouped) <= self.MAX_CATEGORY_FOR_PIE:
                return (
                    table_name,
                    rows,
                    candidate_x,
                    y_match,
                )

        return None

    def _build_candidate_x_fields(
        self,
        columns: list[str],
        rows: list[dict[str, Any]],
        requested_x_field: str,
        y_match: str,
        chart_type: str,
    ) -> list[str]:
        candidates: list[str] = []
        seen: set[str] = set()

        def add_candidate(col: str | None) -> None:
            if not col:
                return
            if col == y_match:
                return
            normalized = self._normalize_name(col)
            if normalized in seen:
                return
            seen.add(normalized)
            candidates.append(col)

        requested_match = self._find_exact_or_normalized_column(columns, requested_x_field)
        add_candidate(requested_match)

        date_columns = [col for col in columns if self._is_date_like_column(col, rows)]
        dimension_columns = [
            col
            for col in columns
            if col != y_match
            and not self._is_weak_metric_name(col)
            and not self._is_probable_numeric_measure(col, rows)
        ]
        dimension_columns = self._rank_dimension_columns(dimension_columns)

        if chart_type == "line":
            for col in date_columns:
                add_candidate(col)
            for col in dimension_columns:
                add_candidate(col)
        elif chart_type == "pie":
            for col in dimension_columns:
                grouped = self._group(rows, col, "__count__")
                if 2 <= len(grouped) <= self.MAX_CATEGORY_FOR_PIE:
                    add_candidate(col)
            for col in date_columns:
                add_candidate(col)
        else:
            for col in dimension_columns:
                add_candidate(col)
            for col in date_columns:
                add_candidate(col)

        for col in columns:
            add_candidate(col)

        return candidates

    def _find_exact_or_normalized_column(self, columns: list[str], target: str) -> str | None:
        if not target:
            return None

        for col in columns:
            if col == target:
                return col

        normalized_target = self._normalize_name(target)
        for col in columns:
            if self._normalize_name(col) == normalized_target:
                return col

        return None

    def _line_chart(
        self,
        table: str,
        x: str,
        y: str,
        records: list[dict[str, Any]],
        title: str,
    ) -> ChartSpec | None:
        grouped = self._group(records, x, y)
        if len(grouped) < 2:
            return None

        items = self._sort_grouped_for_line(grouped)
        x_axis = [k for k, _ in items]
        values = [v for _, v in items]
        series_name = "count" if y == "__count__" else y

        return ChartSpec(
            chart_type="line",
            title=title or (f"Count Over {x}" if y == "__count__" else f"{y} Over {x}"),
            x_axis=x_axis,
            series=[ChartSeries(name=series_name, values=values)],
            meta={"table": table, "x": x, "y": y},
        )

    def _bar_chart(
        self,
        table: str,
        x: str,
        y: str,
        records: list[dict[str, Any]],
        title: str,
    ) -> ChartSpec | None:
        grouped = self._group(records, x, y)
        if len(grouped) < 2:
            return None

        items = sorted(grouped.items(), key=lambda i: (-i[1], i[0]))[: self.MAX_CATEGORY_FOR_BAR]
        series_name = "count" if y == "__count__" else y

        return ChartSpec(
            chart_type="bar",
            title=title or (f"Count by {x}" if y == "__count__" else f"{y} by {x}"),
            x_axis=[k for k, _ in items],
            series=[ChartSeries(name=series_name, values=[v for _, v in items])],
            meta={"table": table, "x": x, "y": y},
        )

    def _pie_chart(
        self,
        table: str,
        x: str,
        y: str,
        records: list[dict[str, Any]],
        title: str,
    ) -> ChartSpec | None:
        grouped = self._group(records, x, y)
        if len(grouped) < 2:
            return None

        items = sorted(grouped.items(), key=lambda i: (-i[1], i[0]))[: self.MAX_CATEGORY_FOR_PIE]
        if len(items) < 2:
            return None

        return ChartSpec(
            chart_type="pie",
            title=title or (f"Distribution by {x}" if y == "__count__" else f"{y} distribution by {x}"),
            labels=[k for k, _ in items],
            values=[v for _, v in items],
            meta={"table": table, "x": x, "y": y},
        )

    def _group(self, records: list[dict[str, Any]], x: str, y: str) -> dict[str, float]:
        result: dict[str, float] = {}

        for row in records:
            if not isinstance(row, dict):
                continue

            raw = row.get(x)
            key = self._normalize_bucket_key(raw)

            if y == "__count__":
                val = 1.0
            else:
                val = self._to_number(row.get(y))

            if not key or val is None:
                continue

            result[key] = result.get(key, 0.0) + float(val)

        return result

    def _sort_grouped_for_line(self, grouped: dict[str, float]) -> list[tuple[str, float]]:
        def parse_key(value: str):
            for fmt in ("%Y-%m", "%Y-%m-%d", "%d-%m-%Y", "%m-%d-%Y", "%d/%m/%Y", "%Y/%m/%d"):
                try:
                    return datetime.strptime(value, fmt)
                except Exception:
                    continue
            return None

        parsed = [(k, v, parse_key(k)) for k, v in grouped.items()]
        if all(item[2] is not None for item in parsed):
            parsed.sort(key=lambda item: item[2])
            return [(k, v) for k, v, _ in parsed]

        return sorted(grouped.items(), key=lambda item: item[0])

    def _normalize_bucket_key(self, raw: Any) -> str:
        try:
            if isinstance(raw, str):
                cleaned = raw.strip()
                for fmt_in, fmt_out in (
                    ("%d-%m-%Y", "%Y-%m"),
                    ("%Y-%m-%d", "%Y-%m"),
                    ("%m-%d-%Y", "%Y-%m"),
                    ("%d/%m/%Y", "%Y-%m"),
                    ("%Y/%m/%d", "%Y-%m"),
                ):
                    try:
                        return datetime.strptime(cleaned, fmt_in).strftime(fmt_out)
                    except Exception:
                        continue
                return cleaned
            return str(raw).strip()
        except Exception:
            return str(raw).strip()

    def _to_number(self, value: Any) -> float | None:
        try:
            return float(str(value).replace(",", ""))
        except Exception:
            return None

    def _build_safe_title(
        self,
        requested_title: str,
        chart_type: str,
        x: str,
        y: str,
    ) -> str:
        requested = str(requested_title or "").strip()
        normalized_requested = self._normalize_name(requested)

        if x and normalized_requested and self._normalize_name(x) in normalized_requested:
            return requested

        if y != "__count__" and y and normalized_requested and self._normalize_name(y) in normalized_requested:
            return requested

        if chart_type == "line":
            return (
                f"Count Over {self._pretty_label(x)}"
                if y == "__count__"
                else f"{self._pretty_label(y)} Over {self._pretty_label(x)}"
            )
        if chart_type == "pie":
            return (
                f"Distribution by {self._pretty_label(x)}"
                if y == "__count__"
                else f"{self._pretty_label(y)} Distribution by {self._pretty_label(x)}"
            )
        return (
            f"Count by {self._pretty_label(x)}"
            if y == "__count__"
            else f"{self._pretty_label(y)} by {self._pretty_label(x)}"
        )

    def _chart_signature(self, spec: ChartSpec) -> str:
        meta = spec.meta or {}
        return f"{spec.chart_type}:{meta.get('table')}:{meta.get('x')}:{meta.get('y')}"

    def _normalize_requested_chart_count(self, value: Any) -> int:
        try:
            count = int(value)
        except Exception:
            count = 3
        return max(1, min(count, self.MAX_CHARTS))

    def _normalize_name(self, value: str) -> str:
        return str(value or "").lower().replace(" ", "").replace("_", "").replace("-", "")

    def _is_weak_metric_name(self, field: str) -> bool:
        name = str(field or "").lower().strip()
        weak_tokens = ("_id", " id", "identifier", "code", "zip", "postal", "phone")
        return name == "id" or any(token in name for token in weak_tokens)

    def _is_date_like_column(self, column: str, rows: list[dict[str, Any]]) -> bool:
        name = str(column or "").strip().lower()
        if any(token in name for token in ("date", "time", "month", "year")):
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

    def _is_probable_numeric_measure(self, column: str, rows: list[dict[str, Any]]) -> bool:
        if self._is_weak_metric_name(column):
            return False

        values = [row.get(column) for row in rows if isinstance(row, dict)]
        numeric = [self._to_number(v) for v in values if v not in (None, "")]
        if not numeric:
            return False

        return len(numeric) >= max(2, len(values) // 2)

    def _rank_dimension_columns(self, columns: list[str]) -> list[str]:
        priority = {
            "region": 1,
            "state": 2,
            "city": 3,
            "retailer": 4,
            "category": 5,
            "segment": 6,
            "product": 7,
        }

        def score(col: str) -> tuple[int, str]:
            normalized = str(col).strip().lower()
            return (priority.get(normalized, 100), normalized)

        return sorted(columns, key=score)

    def _pretty_label(self, value: str) -> str:
        return str(value or "").replace("_", " ").strip().title()

    def _apply_query_filters(
        self,
        rows: list[dict[str, Any]],
        filters: dict[str, Any],
    ) -> list[dict[str, Any]]:
        if not filters or not rows:
            return rows

        filtered = rows

        year = filters.get("year")
        if year:
            year_str = str(year)

            def match_year(row: dict[str, Any]) -> bool:
                for key, value in row.items():
                    if value in (None, ""):
                        continue
                    key_name = str(key).lower()
                    text = str(value).strip()
                    if "date" in key_name or "time" in key_name or "year" in key_name:
                        if year_str in text:
                            return True
                return False

            filtered = [r for r in filtered if match_year(r)]

        region = filters.get("region")
        if region:
            region_text = str(region).strip().lower()
            filtered = [
                r for r in filtered
                if any(
                    region_text in str(v).strip().lower()
                    for v in r.values()
                    if v not in (None, "")
                )
            ]

        retailer = filters.get("retailer")
        if retailer:
            retailer_text = str(retailer).strip().lower()
            filtered = [
                r for r in filtered
                if any(
                    retailer_text in str(v).strip().lower()
                    for v in r.values()
                    if v not in (None, "")
                )
            ]

        state = filters.get("state")
        if state:
            state_text = str(state).strip().lower()
            filtered = [
                r for r in filtered
                if any(
                    state_text in str(v).strip().lower()
                    for v in r.values()
                    if v not in (None, "")
                )
            ]

        city = filters.get("city")
        if city:
            city_text = str(city).strip().lower()
            filtered = [
                r for r in filtered
                if any(
                    city_text in str(v).strip().lower()
                    for v in r.values()
                    if v not in (None, "")
                )
            ]

        logger.info(
            "Applied query filters | before=%d after=%d filters=%s",
            len(rows),
            len(filtered),
            filters,
        )
        return filtered