from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.agents.rag_agent import RagAgent
from app.config import settings
from app.graph.graph import build_graph
from app.schemas.response_schema import APIResponse
from app.schemas.table_schema import TableSpec
from app.services.pdf_service import PDFService
from app.services.supabase_service import SupabaseService
from app.utils.logger import get_logger
from app.utils.validators import (
    get_configuration_status,
    sanitize_filename,
    validate_query,
)

logger = get_logger(__name__)

app = FastAPI(title=settings.app_name, debug=settings.debug)
print("=== LOADED app.main WITH CORS ===")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.local_dev_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

supabase_service = SupabaseService()
rag_agent = RagAgent(supabase_service=supabase_service)
graph = build_graph(rag_agent=rag_agent)

# IMPORTANT:
# PDFService is still used for PDF ingestion/extraction on upload.
# We are no longer using backend PDF export/download generation.
pdf_service = PDFService()

# STRICT DEV STORAGE:
# Stores the exact last generated report in server memory.
# This is NOT for backend PDF generation anymore.
# It exists so download intent can reuse exact report metadata/state.
LATEST_REPORT = None


class QueryPayload(BaseModel):
    query: str = Field(..., min_length=1)
    document_id: str | None = None


class UploadResponse(BaseModel):
    document_id: str
    filename: str
    content_type: str
    size_bytes: int
    status: str = "uploaded"


@app.on_event("startup")
def on_startup() -> None:
    logger.info(
        "App startup | env=%s host=%s port=%d cors_origins=%s",
        settings.app_env,
        settings.host,
        settings.port,
        settings.local_dev_cors_origins(),
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/debug/app-info")
def debug_app_info() -> dict[str, object]:
    return {
        "app_name": settings.app_name,
        "app_env": settings.app_env,
        "cors_allow_origins": settings.local_dev_cors_origins(),
    }


@app.get("/config-status")
def config_status() -> dict[str, object]:
    return get_configuration_status(settings)


def _load_tables_for_document(document_id: str) -> list[TableSpec]:
    tables: list[TableSpec] = []
    stored_tables = supabase_service.get_document_tables(document_id)

    for item in stored_tables:
        try:
            tables.append(TableSpec(**item))
        except Exception:
            try:
                tables.append(
                    TableSpec(
                        name=item.get("name"),
                        columns=item.get("columns") or [],
                        rows=item.get("rows") or [],
                        row_count=item.get("row_count") or 0,
                        numeric_columns=item.get("numeric_columns") or [],
                        preview=item.get("preview") or [],
                    )
                )
            except Exception:
                continue

    return tables


def _load_sources_for_document(document_id: str) -> list[str]:
    document = supabase_service.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="document_id not found")

    sources = [f"document://{document_id}"]
    if document.get("storage_path"):
        sources.append(document["storage_path"])

    return sources


@app.post("/query", response_model=APIResponse)
def query(payload: QueryPayload) -> APIResponse:
    try:
        global LATEST_REPORT

        user_query = validate_query(payload.query)
        logger.info("Query request received | has_document=%s", bool(payload.document_id))

        tables: list[TableSpec] = []
        sources: list[str] = []

        if payload.document_id:
            tables = _load_tables_for_document(payload.document_id)
            sources = _load_sources_for_document(payload.document_id)

        print("DOCUMENT ID:", payload.document_id)
        print("TABLES LOADED FROM DB:", len(tables))
        if tables:
            print("FIRST TABLE:", tables[0].model_dump())

        state = graph.invoke(
            query=user_query,
            document_id=payload.document_id,
            tables=tables,
            sources=sources,
            saved_report=LATEST_REPORT,
        )

        # STRICT RULE:
        # Save latest report only when an actual report was generated.
        # Frontend download must use the exact already-rendered report UI.
        # Backend keeps this only for route/formatter state reuse.
        if state.route in {"report_only", "hybrid"} and state.report_output is not None:
            LATEST_REPORT = state.report_output
            logger.info(
                "Latest report saved in memory | title=%s route=%s",
                getattr(state.report_output, "title", None),
                state.route,
            )

        if state.errors:
            logger.warning("Graph completed with errors: %s", state.errors)

        if not state.formatter_output:
            raise HTTPException(status_code=500, detail="Unable to format final response.")

        logger.info(
            "Formatter output generated | route=%s has_report=%s download_ready=%s",
            state.route,
            bool(state.report_output),
            bool((state.formatter_output or {}).get("download_ready")),
        )

        response_payload = dict(state.formatter_output or {})
        response_payload["document_id"] = payload.document_id

        return APIResponse(**response_payload)

    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during /query execution")
        raise HTTPException(status_code=500, detail="Failed to process query.") from exc


@app.post("/upload", response_model=UploadResponse)
async def upload(file: UploadFile = File(...)) -> UploadResponse:
    try:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        safe_name = sanitize_filename(file.filename or "uploaded_file.pdf")

        if not safe_name.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Only PDF files are allowed.")

        if not content.startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail="Invalid PDF file.")

        document_id = str(uuid4())

        ingestion = pdf_service.ingest_bytes(content=content, source_path=safe_name)

        if not ingestion.raw_text.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from PDF.")
        if not ingestion.chunks:
            raise HTTPException(status_code=400, detail="No text chunks could be created from PDF.")
        if not ingestion.embeddings:
            raise HTTPException(status_code=500, detail="Failed to generate embeddings for PDF.")

        storage_path = supabase_service.upload_pdf_bytes(
            document_id=document_id,
            filename=safe_name,
            content=content,
            content_type=file.content_type or "application/pdf",
        )

        document_record = ingestion.build_document_record(
            document_id=document_id,
            file_name=safe_name,
            file_type=file.content_type or "application/pdf",
            storage_path=storage_path,
        )

        chunk_records = ingestion.build_chunk_records(document_id=document_id)
        table_records = ingestion.build_table_records(document_id=document_id)

        supabase_service.insert_document_record(document_record)
        supabase_service.insert_chunk_records(chunk_records)
        supabase_service.insert_table_records(table_records)

        return UploadResponse(
            document_id=document_id,
            filename=safe_name,
            content_type=file.content_type or "application/pdf",
            size_bytes=len(content),
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unexpected error during /upload execution")
        raise HTTPException(status_code=500, detail="Failed to process upload.") from exc


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=settings.debug)