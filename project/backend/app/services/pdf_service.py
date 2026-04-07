from __future__ import annotations

from io import BytesIO
from typing import Any

from pydantic import BaseModel, Field

from app.ingestion.chunker import chunk_text
from app.ingestion.embedder import embed_chunks
from app.ingestion.pdf_loader import load_pdf
from app.ingestion.table_extractor import extract_tables
from app.ingestion.text_extractor import extract_text
from app.schemas.table_schema import TableSpec
from app.utils.logger import get_logger

logger = get_logger(__name__)


class DocumentMetadata(BaseModel):
    source_path: str
    file_size_bytes: int
    chunk_count: int
    table_count: int


class IngestionResult(BaseModel):
    metadata: DocumentMetadata
    raw_text: str
    chunks: list[str] = Field(default_factory=list)
    embeddings: list[list[float]] = Field(default_factory=list)
    tables: list[TableSpec] = Field(default_factory=list)

    def build_table_records(
        self,
        document_id: str,
        extra_metadata: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []

        for index, table in enumerate(self.tables):
            table_metadata = {
                "source_path": self.metadata.source_path,
                "table_index": index,
                "row_count": table.row_count,
                "numeric_columns": table.numeric_columns,
                "metrics": table.metrics,
                "dimensions": table.dimensions,
                "date_columns": table.date_columns,
                "chart_ready": table.chart_ready,
                "extraction_mode": table.extraction_mode,
                "confidence": table.confidence,
            }

            if extra_metadata:
                table_metadata.update(extra_metadata)

            records.append(
                {
                    "document_id": document_id,
                    "table_index": index,
                    "name": table.name or f"table_{index + 1}",
                    "columns": table.columns,
                    "rows": table.rows,
                    "row_count": table.row_count,
                    "numeric_columns": table.numeric_columns,
                    "preview": table.preview,
                    "metadata": table_metadata,
                }
            )

        return records

    def build_document_record(
        self,
        document_id: str,
        file_name: str,
        file_type: str | None,
        storage_path: str | None,
        title: str | None = None,
        extra_metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        metadata = {
            "chunk_count": self.metadata.chunk_count,
            "table_count": self.metadata.table_count,
            "file_size_bytes": self.metadata.file_size_bytes,
            "source_path": self.metadata.source_path,
        }

        if extra_metadata:
            metadata.update(extra_metadata)

        return {
            "id": document_id,
            "file_name": file_name,
            "file_type": file_type,
            "title": title or file_name,
            "storage_path": storage_path,
            "metadata": metadata,
        }

    def build_chunk_records(
        self,
        document_id: str,
        extra_metadata: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        safe_size = min(len(self.chunks), len(self.embeddings))

        for index in range(safe_size):
            chunk_metadata = {
                "source_path": self.metadata.source_path,
                "chunk_index": index,
            }

            if extra_metadata:
                chunk_metadata.update(extra_metadata)

            records.append(
                {
                    "document_id": document_id,
                    "chunk_index": index,
                    "content": self.chunks[index],
                    "embedding": self.embeddings[index],
                    "metadata": chunk_metadata,
                }
            )

        return records


class PDFService:
    """
    PDF ingestion service only.

    Responsibilities:
    - load PDF bytes
    - extract raw text
    - chunk text
    - extract tables
    - generate embeddings

    Report PDF export is no longer handled here.
    Frontend now exports the rendered report UI as PDF.
    """

    def ingest(self, path: str) -> IngestionResult:
        pdf_bytes = self._safe_load_pdf(path)
        return self._build_ingestion_result(pdf_bytes=pdf_bytes, source_path=path)

    def ingest_bytes(self, content: bytes, source_path: str) -> IngestionResult:
        pdf_bytes = self._safe_normalize_pdf_bytes(content)
        return self._build_ingestion_result(pdf_bytes=pdf_bytes, source_path=source_path)

    def _build_ingestion_result(self, pdf_bytes: bytes, source_path: str) -> IngestionResult:
        raw_text = self._safe_extract_text(pdf_bytes)
        logger.info("RAW TEXT SAMPLE START | %s", raw_text[:2000])
        logger.info("RAW TEXT SAMPLE END")

        chunks = self._safe_chunk_text(raw_text)
        tables = self._safe_extract_tables(raw_text=raw_text, pdf_bytes=pdf_bytes)

        for i, table in enumerate(tables):
            logger.info(
                "TABLE %d | rows=%d cols=%d metrics=%s dims=%s mode=%s",
                i,
                table.row_count,
                len(table.columns),
                table.metrics,
                table.dimensions,
                table.extraction_mode,
            )

        embeddings = self._safe_embed_chunks(chunks)

        if len(embeddings) != len(chunks):
            logger.warning(
                "Embedding count mismatch | chunks=%d embeddings=%d",
                len(chunks),
                len(embeddings),
            )
            safe_size = min(len(chunks), len(embeddings))
            chunks = chunks[:safe_size]
            embeddings = embeddings[:safe_size]

        metadata = DocumentMetadata(
            source_path=source_path,
            file_size_bytes=len(pdf_bytes),
            chunk_count=len(chunks),
            table_count=len(tables),
        )

        logger.info(
            "PDF ingestion completed | source=%s bytes=%d text_len=%d chunks=%d tables=%d embeddings=%d",
            source_path,
            len(pdf_bytes),
            len(raw_text),
            len(chunks),
            len(tables),
            len(embeddings),
        )

        return IngestionResult(
            metadata=metadata,
            raw_text=raw_text,
            chunks=chunks,
            embeddings=embeddings,
            tables=tables,
        )

    def _extract_tables_with_pdfplumber(self, pdf_bytes: bytes) -> list[TableSpec]:
        if not pdf_bytes:
            return []

        try:
            import pdfplumber
        except Exception:
            logger.warning("pdfplumber is not installed; skipping structured table extraction.")
            return []

        extracted_tables: list[TableSpec] = []

        try:
            with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
                for page_index, page in enumerate(pdf.pages, start=1):
                    page_tables = page.extract_tables() or []

                    for table_index, raw_table in enumerate(page_tables, start=1):
                        normalized = self._normalize_pdfplumber_table(
                            raw_table=raw_table,
                            table_name=f"page_{page_index}_table_{table_index}",
                        )
                        if normalized is not None:
                            extracted_tables.append(normalized)

            logger.info(
                "Structured table extraction with pdfplumber completed | extracted=%d",
                len(extracted_tables),
            )
            return extracted_tables

        except Exception as exc:
            logger.warning("pdfplumber table extraction failed | error=%s", exc)
            return []

    def _normalize_pdfplumber_table(
        self,
        raw_table: list[list[Any]],
        table_name: str,
    ) -> TableSpec | None:
        if not isinstance(raw_table, list) or len(raw_table) < 2:
            return None

        header_row = raw_table[0]
        if not isinstance(header_row, list):
            return None

        columns: list[str] = []
        seen: dict[str, int] = {}

        for idx, cell in enumerate(header_row):
            text = str(cell or "").replace("\x00", "").strip().lower()
            text = text.replace("\n", " ")
            text = " ".join(text.split())
            text = text.replace(" ", "_")
            text = "".join(ch for ch in text if ch.isalnum() or ch == "_")

            if not text:
                text = f"column_{idx + 1}"

            if text not in seen:
                seen[text] = 0
                columns.append(text)
            else:
                seen[text] += 1
                columns.append(f"{text}_{seen[text]}")

        if len(columns) < 2:
            return None

        rows: list[dict[str, Any]] = []

        for raw_row in raw_table[1:]:
            if not isinstance(raw_row, list):
                continue
            if len(raw_row) != len(columns):
                continue

            row_dict: dict[str, Any] = {}
            for col, value in zip(columns, raw_row):
                cleaned = self._clean_table_value(value)
                row_dict[col] = cleaned

            if any(value not in ("", None) for value in row_dict.values()):
                rows.append(row_dict)

        if len(rows) < 2:
            return None

        numeric_columns: list[str] = []
        for col in columns:
            values = [row.get(col) for row in rows if row.get(col) not in ("", None)]
            if values and all(isinstance(value, (int, float)) for value in values):
                numeric_columns.append(col)

        return TableSpec(
            name=table_name,
            columns=columns,
            rows=rows[:50],
            row_count=min(len(rows), 50),
            numeric_columns=numeric_columns,
            preview=rows[:5],
        )

    @staticmethod
    def _clean_table_value(value: Any) -> Any:
        if value is None:
            return ""

        if isinstance(value, bytes):
            return ""

        text = str(value).replace("\x00", "").strip()
        if not text:
            return ""

        compact = text.replace(",", "")

        try:
            if compact.isdigit() or (compact.startswith("-") and compact[1:].isdigit()):
                return int(compact)
            return float(compact)
        except Exception:
            return text

    @staticmethod
    def _safe_normalize_pdf_bytes(content: bytes) -> bytes:
        if isinstance(content, bytes):
            return content
        if isinstance(content, str):
            return content.encode("utf-8", errors="ignore")
        return b""

    def _safe_load_pdf(self, path: str) -> bytes:
        try:
            pdf_bytes = load_pdf(path)

            if isinstance(pdf_bytes, bytes):
                return pdf_bytes

            logger.warning(
                "load_pdf returned unsupported type=%s for path=%s",
                type(pdf_bytes).__name__,
                path,
            )
            return b""

        except Exception as exc:
            logger.exception("Failed to load PDF | path=%s error=%s", path, exc)
            return b""

    def _safe_extract_text(self, pdf_bytes: bytes) -> str:
        if not pdf_bytes:
            logger.warning("No PDF bytes available for text extraction.")
            return ""

        try:
            raw_text = extract_text(pdf_bytes)

            if isinstance(raw_text, bytes):
                logger.warning("extract_text returned bytes; decoding to utf-8.")
                raw_text = raw_text.decode("utf-8", errors="ignore")
            elif raw_text is None:
                raw_text = ""
            elif not isinstance(raw_text, str):
                raw_text = str(raw_text)

            raw_text = raw_text.strip()

            if not raw_text:
                logger.warning("PDF text extraction returned empty content.")

            return raw_text

        except Exception as exc:
            logger.exception("Text extraction failed | error=%s", exc)
            return ""

    def _safe_chunk_text(self, raw_text: str) -> list[str]:
        if not raw_text:
            return []

        try:
            chunks = chunk_text(raw_text)

            if not isinstance(chunks, list):
                logger.warning("chunk_text returned non-list type=%s", type(chunks).__name__)
                return []

            return [str(chunk).strip() for chunk in chunks if str(chunk).strip()]

        except Exception as exc:
            logger.exception("Chunking failed | error=%s", exc)
            return []

    def _safe_extract_tables(self, raw_text: str, pdf_bytes: bytes) -> list[TableSpec]:
        all_tables: list[TableSpec] = []

        structured_tables = self._extract_tables_with_pdfplumber(pdf_bytes)
        if structured_tables:
            logger.info("Structured tables found | count=%d", len(structured_tables))
            for table in structured_tables:
                table.extraction_mode = "pdfplumber"
                table.confidence = 0.9
            all_tables.extend(structured_tables)

        if raw_text:
            try:
                text_tables = extract_tables(raw_text) or []
                logger.info("Text-based extraction | count=%d", len(text_tables))
                all_tables.extend(text_tables)
            except Exception as exc:
                logger.warning("Table extraction from text failed | error=%s", exc)

        if not all_tables:
            logger.info("No tables extracted from any method.")
            return []

        normalized_tables: list[TableSpec] = []
        for table in all_tables:
            try:
                normalized = table if isinstance(table, TableSpec) else TableSpec(**table)
                if self._is_usable_table(normalized):
                    normalized_tables.append(normalized)
            except Exception:
                continue

        if not normalized_tables:
            return []

        normalized_tables.sort(
            key=lambda table: (
                table.confidence,
                table.row_count,
                len(table.metrics),
                len(table.columns),
            ),
            reverse=True,
        )

        logger.info(
            "Final table selection | total=%d best_rows=%d mode=%s",
            len(normalized_tables),
            normalized_tables[0].row_count,
            normalized_tables[0].extraction_mode,
        )

        return normalized_tables[:5]

    def _safe_embed_chunks(self, chunks: list[str]) -> list[list[float]]:
        if not chunks:
            return []

        try:
            embeddings = embed_chunks(chunks)

            if not isinstance(embeddings, list):
                logger.warning("embed_chunks returned non-list type=%s", type(embeddings).__name__)
                return []

            safe_embeddings: list[list[float]] = []
            for embedding in embeddings:
                if not isinstance(embedding, list):
                    continue
                try:
                    safe_embeddings.append([float(value) for value in embedding])
                except (TypeError, ValueError):
                    continue

            return safe_embeddings

        except Exception as exc:
            logger.exception("Embedding generation failed | error=%s", exc)
            return []

    @staticmethod
    def _is_usable_table(table: TableSpec) -> bool:
        if not isinstance(table, TableSpec):
            return False
        if not table.rows:
            return False
        if table.columns and len(table.columns) >= 1:
            return True
        return any(isinstance(row, dict) and row for row in table.rows)