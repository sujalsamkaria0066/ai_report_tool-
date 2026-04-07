from __future__ import annotations

import re
from math import isnan
from typing import Any

from app.schemas.table_schema import TableSpec
from app.utils.logger import get_logger

logger = get_logger(__name__)

TABLE_DELIMITERS = ("|", "\t", ",")
MAX_TABLE_ROWS = 50
MAX_PREVIEW_ROWS = 5
BINARY_CHAR_RATIO_THRESHOLD = 0.20
MAX_TABLES = 10

KNOWN_METRIC_KEYWORDS = {
    "sales",
    "revenue",
    "profit",
    "cost",
    "amount",
    "total",
    "price",
    "unit_price",
    "operating_profit",
    "gross_profit",
    "margin",
    "discount",
    "units_sold",
    "units",
    "quantity",
    "qty",
    "value",
    "count",
    "volume",
    "expense",
    "income",
    "avg",
    "average",
    "rate",
    "score",
}

KNOWN_DIMENSION_KEYWORDS = {
    "region",
    "state",
    "city",
    "retailer",
    "product",
    "category",
    "segment",
    "customer",
    "country",
    "market",
    "channel",
    "brand",
    "store",
    "location",
    "territory",
    "department",
    "division",
    "type",
    "group",
    "class",
    "name",
}

KNOWN_DATE_KEYWORDS = {
    "date",
    "invoice_date",
    "order_date",
    "month",
    "year",
    "quarter",
    "day",
    "week",
    "period",
}

ID_LIKE_TOKENS = {
    "id",
    "_id",
    "identifier",
    "code",
    "phone",
    "mobile",
    "zip",
    "postal",
    "pincode",
    "sku",
}


def clean_column_name(name: Any, index: int) -> str:
    text = str(name or "").replace("\x00", "").replace("\u0000", "").strip().lower()
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^a-zA-Z0-9_]", "", text)
    if not text:
        return f"column_{index + 1}"
    return text


def _looks_like_binary(text: str) -> bool:
    if not text:
        return False
    non_printable = sum(1 for ch in text if ord(ch) < 9 or (13 < ord(ch) < 32))
    return (non_printable / len(text)) > BINARY_CHAR_RATIO_THRESHOLD


def _looks_like_compressed_blob(text: str) -> bool:
    compact = text.strip()
    if len(compact) < 80:
        return False
    if " " in compact:
        return False
    symbol_count = sum(1 for ch in compact if not ch.isalnum())
    return symbol_count > (len(compact) * 0.25)


def sanitize_value(value: Any) -> Any:
    if value is None:
        return ""

    if isinstance(value, bytes):
        return ""

    if isinstance(value, float) and isnan(value):
        return ""

    if isinstance(value, str):
        stripped = value.replace("\x00", "").replace("\u0000", "").strip()
        if not stripped:
            return ""

        if _looks_like_binary(stripped) or _looks_like_compressed_blob(stripped):
            return ""

        compact = stripped.replace(",", "")

        int_match = re.fullmatch(r"[-+]?\d+", compact)
        float_match = re.fullmatch(r"[-+]?\d*\.\d+", compact)

        if int_match:
            try:
                return int(compact)
            except ValueError:
                return stripped

        if float_match:
            try:
                return float(compact)
            except ValueError:
                return stripped

        return stripped

    return value


def _to_number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except Exception:
        return None


def _is_id_like_column(name: str) -> bool:
    lower = str(name or "").strip().lower()
    if not lower:
        return False

    if lower == "id":
        return True
    if lower.endswith("_id"):
        return True
    if lower.startswith("id_"):
        return True
    return any(token in lower for token in ID_LIKE_TOKENS)


def detect_numeric_columns(rows: list[dict[str, Any]], columns: list[str]) -> list[str]:
    numeric_columns: list[str] = []

    for column in columns:
        values = [row.get(column) for row in rows if row.get(column) not in ("", None)]
        if not values:
            continue

        numeric_like = [_to_number(v) for v in values]
        numeric_like = [v for v in numeric_like if v is not None]

        if numeric_like and len(numeric_like) >= max(1, len(values) // 2):
            numeric_columns.append(column)

    return numeric_columns


def _detect_date_columns(columns: list[str], rows: list[dict[str, Any]]) -> list[str]:
    detected: list[str] = []
    date_pattern = re.compile(r"^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}$")

    for col in columns:
        lower = col.lower()
        if any(keyword in lower for keyword in KNOWN_DATE_KEYWORDS):
            detected.append(col)
            continue

        values = [str(row.get(col, "")).strip() for row in rows[:20] if row.get(col) not in ("", None)]
        if values and sum(1 for v in values if date_pattern.match(v)) >= max(1, len(values) // 2):
            detected.append(col)

    return detected


def _detect_metrics(columns: list[str], numeric_columns: list[str]) -> list[str]:
    metrics: list[str] = []

    for col in numeric_columns:
        lower = col.lower()

        if _is_id_like_column(lower):
            continue

        if any(keyword in lower for keyword in KNOWN_METRIC_KEYWORDS):
            metrics.append(col)
            continue

        if any(token in lower for token in ("amt", "qty", "value", "count", "num", "score", "rate")):
            metrics.append(col)

    if not metrics and numeric_columns:
        metrics = [col for col in numeric_columns if not _is_id_like_column(col)]

    return metrics


def _detect_dimensions(columns: list[str], metrics: list[str], date_columns: list[str]) -> list[str]:
    excluded = set(metrics) | set(date_columns)
    dimensions: list[str] = []

    for col in columns:
        if col in excluded:
            continue

        lower = col.lower()

        if _is_id_like_column(lower):
            continue

        if any(keyword in lower for keyword in KNOWN_DIMENSION_KEYWORDS):
            dimensions.append(col)

    if not dimensions:
        dimensions = [
            col
            for col in columns
            if col not in excluded and not _is_id_like_column(col)
        ]

    return dimensions


def _is_readable_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return True

    text = str(value).strip()
    if not text:
        return False

    alpha_count = sum(1 for ch in text if ch.isalpha())
    digit_count = sum(1 for ch in text if ch.isdigit())
    printable_count = sum(1 for ch in text if ch.isprintable())

    if printable_count == 0:
        return False

    symbol_count = len(text) - alpha_count - digit_count - sum(1 for ch in text if ch.isspace())
    return (alpha_count + digit_count) > 0 and symbol_count < len(text) * 0.6


def generate_table_preview(rows: list[dict[str, Any]], limit: int = MAX_PREVIEW_ROWS) -> list[dict[str, Any]]:
    return rows[:limit]


def _build_table_spec(
    table_name: str,
    columns: list[str],
    rows: list[dict[str, Any]],
    extraction_mode: str,
    confidence: float,
) -> TableSpec:
    numeric_columns = detect_numeric_columns(rows, columns)
    date_columns = _detect_date_columns(columns, rows)
    metrics = _detect_metrics(columns, numeric_columns)
    dimensions = _detect_dimensions(columns, metrics, date_columns)

    return TableSpec(
        name=table_name,
        columns=columns,
        rows=rows,
        row_count=len(rows),
        numeric_columns=numeric_columns,
        metrics=metrics,
        dimensions=dimensions,
        date_columns=date_columns,
        preview=generate_table_preview(rows),
        extraction_mode=extraction_mode,
        confidence=confidence,
    )


def _normalize_table_rows(raw_rows: list[list[Any]], table_name: str) -> TableSpec | None:
    if len(raw_rows) < 2:
        return None

    header = [clean_column_name(name, idx) for idx, name in enumerate(raw_rows[0])]

    seen: dict[str, int] = {}
    unique_header: list[str] = []

    for col in header:
        if col not in seen:
            seen[col] = 0
            unique_header.append(col)
        else:
            seen[col] += 1
            unique_header.append(f"{col}_{seen[col]}")

    if len(unique_header) < 2:
        return None

    normalized_rows: list[dict[str, Any]] = []

    for row in raw_rows[1:]:
        if not row:
            continue

        if len(row) < len(unique_header):
            row = row + [""] * (len(unique_header) - len(row))
        elif len(row) > len(unique_header):
            row = row[: len(unique_header)]

        normalized_row: dict[str, Any] = {}
        for col_name, value in zip(unique_header, row):
            normalized_row[col_name] = sanitize_value(value)

        if any(value not in ("", None) for value in normalized_row.values()):
            normalized_rows.append(normalized_row)

        if len(normalized_rows) >= MAX_TABLE_ROWS:
            break

    if not normalized_rows:
        return None

    total_values = 0
    readable_values = 0

    for row in normalized_rows:
        for value in row.values():
            if value in ("", None):
                continue
            total_values += 1
            if _is_readable_value(value):
                readable_values += 1

    if total_values == 0:
        return None

    readable_ratio = readable_values / total_values
    if readable_ratio < 0.1:
        return None

    return _build_table_spec(
        table_name=table_name,
        columns=unique_header,
        rows=normalized_rows,
        extraction_mode="heuristic_table",
        confidence=0.75,
    )


def _normalize_content_to_text(content: Any) -> str:
    if content is None:
        return ""

    if isinstance(content, bytes):
        try:
            return content.decode("utf-8", errors="ignore").strip()
        except Exception:
            return content.decode("latin-1", errors="ignore").strip()

    if isinstance(content, str):
        return content.strip()

    return str(content).strip()


def _normalize_cell(cell: str) -> str:
    return str(cell).replace("\x00", "").replace("\u0000", "").strip()


def _split_row(line: str) -> list[str] | None:
    for delimiter in TABLE_DELIMITERS:
        if delimiter in line:
            cells = [_normalize_cell(cell) for cell in line.split(delimiter)]
            non_empty = [cell for cell in cells if cell != ""]
            if len(non_empty) > 1:
                return cells

    space_split = [cell.strip() for cell in re.split(r"\s{2,}", line) if cell.strip()]
    if len(space_split) > 1:
        return space_split

    return None


def _collect_candidate_blocks(lines: list[str]) -> list[list[list[str]]]:
    blocks: list[list[list[str]]] = []
    current_block: list[list[str]] = []

    for line in lines:
        split = _split_row(line)
        if split:
            current_block.append(split)
        else:
            if len(current_block) >= 2:
                blocks.append(current_block)
            current_block = []

    if len(current_block) >= 2:
        blocks.append(current_block)

    return blocks


def _extract_business_record_table(lines: list[str]) -> list[TableSpec]:
    if len(lines) < 2:
        return []

    header_line = lines[0].strip().lower()
    if "retailer" not in header_line or "invoice date" not in header_line:
        return []

    columns = ["retailer", "retailer_id", "invoice_date", "region", "state", "city"]

    pattern = re.compile(
        r"^(?P<retailer>.+?)\s+"
        r"(?P<retailer_id>\d+)\s+"
        r"(?P<invoice_date>\d{2}-\d{2}-\d{4})\s+"
        r"(?P<region>Northeast|Southeast|South|Midwest|West)\s+"
        r"(?P<state>[A-Za-z]+(?:\s+[A-Za-z]+)?)\s+"
        r"(?P<city>[A-Za-z]+(?:\s+[A-Za-z]+)?)$"
    )

    rows: list[dict[str, Any]] = []

    for line in lines[1:]:
        text = line.strip()
        if not text:
            continue

        match = pattern.match(text)
        if not match:
            continue

        row = {
            "retailer": sanitize_value(match.group("retailer")),
            "retailer_id": sanitize_value(match.group("retailer_id")),
            "invoice_date": sanitize_value(match.group("invoice_date")),
            "region": sanitize_value(match.group("region")),
            "state": sanitize_value(match.group("state")),
            "city": sanitize_value(match.group("city")),
        }
        rows.append(row)

        if len(rows) >= MAX_TABLE_ROWS:
            break

    if not rows:
        return []

    return [
        _build_table_spec(
            table_name="business_record_table_1",
            columns=columns,
            rows=rows,
            extraction_mode="business_record_pattern",
            confidence=0.65,
        )
    ]


def _score_table_spec(table: TableSpec) -> tuple[int, int, int, float]:
    metric_score = len(getattr(table, "metrics", []) or [])
    numeric_score = len(getattr(table, "numeric_columns", []) or [])
    dimension_score = len(getattr(table, "dimensions", []) or [])
    confidence_score = float(getattr(table, "confidence", 0.0) or 0.0)
    return (metric_score, numeric_score, dimension_score, confidence_score)


def extract_tables(content: Any) -> list[TableSpec]:
    if not content:
        logger.info("Table extraction skipped: empty payload.")
        return []

    text = _normalize_content_to_text(content)
    if not text:
        logger.info("Table extraction skipped: normalized text empty.")
        return []

    if _looks_like_binary(text):
        logger.warning("Table extraction skipped: payload looks binary/unreadable.")
        logger.info("Table extraction stats | extracted=0 normalized=0 skipped_unreadable=1")
        return []

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        logger.info("Table extraction stats | extracted=0 normalized=0 skipped_unreadable=0")
        return []

    logger.info("LINES SAMPLE | %s", lines[:20])

    # 1. generic heuristic table extraction FIRST
    candidate_blocks = _collect_candidate_blocks(lines)
    logger.info("CANDIDATE BLOCK COUNT | %d", len(candidate_blocks))
    if candidate_blocks:
        logger.info("FIRST BLOCK SAMPLE | %s", candidate_blocks[0][:5])

    normalized_tables: list[TableSpec] = []
    skipped_unreadable = 0

    for index, block in enumerate(candidate_blocks, start=1):
        normalized = _normalize_table_rows(block, table_name=f"extracted_table_{index}")
        if normalized is None:
            skipped_unreadable += 1
            continue
        normalized_tables.append(normalized)

    # 2. business-record fallback only if heuristic result is weak or empty
    business_tables = _extract_business_record_table(lines)

    selected_tables = normalized_tables
    used_fallback = False

    if business_tables:
        if not normalized_tables:
            selected_tables = business_tables
            used_fallback = True
        else:
            best_normalized = max(normalized_tables, key=_score_table_spec)
            best_business = max(business_tables, key=_score_table_spec)
            if _score_table_spec(best_business) > _score_table_spec(best_normalized):
                selected_tables = business_tables
                used_fallback = True

    logger.info(
        "Table extraction stats | extracted=%d normalized=%d skipped_unreadable=%d fallback_used=%d",
        len(candidate_blocks),
        len(normalized_tables),
        skipped_unreadable,
        1 if used_fallback else 0,
    )

    return selected_tables[:MAX_TABLES]