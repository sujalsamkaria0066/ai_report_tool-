from __future__ import annotations

from typing import Any

from supabase import Client, create_client

from app.config import settings


class SupabaseService:
    def __init__(self) -> None:
        if not settings.supabase_url:
            raise ValueError("SUPABASE_URL is missing")
        if not settings.supabase_service_role_key:
            raise ValueError("SUPABASE_SERVICE_ROLE_KEY is missing")

        self.client: Client = create_client(
            settings.supabase_url,
            settings.supabase_service_role_key,
        )
        self.bucket = "documents"
        self.documents_table = settings.supabase_documents_table
        self.chunks_table = settings.supabase_chunks_table
        self.match_function = settings.supabase_match_function
        self.tables_table = settings.supabase_tables_table
    def upload_pdf_bytes(
        self,
        document_id: str,
        filename: str,
        content: bytes,
        content_type: str | None = "application/pdf",
    ) -> str:
        storage_path = f"{document_id}/{filename}"

        self.client.storage.from_(self.bucket).upload(
            path=storage_path,
            file=content,
            file_options={"content-type": content_type or "application/pdf"},
        )

        return storage_path

    def insert_document_record(self, record: dict[str, Any]) -> dict[str, Any]:
        result = self.client.table(self.documents_table).insert(record).execute()
        return result.data[0] if result.data else record

    def insert_chunk_records(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not records:
            return []
        result = self.client.table(self.chunks_table).insert(records).execute()
        return result.data or []

    def insert_table_records(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        print("INSERTING TABLE RECORDS:", len(records))
        if not records:
            print("NO TABLES TO INSERT")
            return []
        result = self.client.table(self.tables_table).insert(records).execute()
        print("INSERT SUCCESS:", result)
        return result.data or []
    def get_document(self, document_id: str) -> dict[str, Any] | None:
        result = (
            self.client.table(self.documents_table)
            .select("*")
            .eq("id", document_id)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    def get_document_tables(self, document_id: str) -> list[dict[str, Any]]:
        if not document_id:
            return []

        result = (
            self.client.table(self.tables_table)
            .select("*")
            .eq("document_id", document_id)
            .order("table_index")
            .execute()
        )
        return result.data or []
    def match_document_chunks(
        self,
        query_embedding: list[float],
        match_count: int = 5,
        document_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        result = self.client.rpc(
            self.match_function,
            {
                "query_embedding": query_embedding,
                "match_count": match_count,
                "document_filter": document_filter,
            },
        ).execute()
        return result.data or []

    def get_document_chunks(
        self,
        document_id: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """
        Return the earliest chunks for a document.
        Useful for broad queries like:
        - what is this document about
        - summarize this document
        - give an overview
        """
        if not document_id:
            return []

        result = (
            self.client.table(self.chunks_table)
            .select("id, document_id, chunk_index, content, metadata")
            .eq("document_id", document_id)
            .order("chunk_index")
            .limit(limit)
            .execute()
        )
        return result.data or []