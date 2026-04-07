from __future__ import annotations

from typing import Any

from langchain_community.vectorstores import SupabaseVectorStore
from langchain_huggingface import HuggingFaceEmbeddings

from app.config import settings
from app.prompts.rag_prompt import build_rag_prompt
from app.services.llm_service import LLMService
from app.services.supabase_service import SupabaseService


class RagAgent:
    def __init__(
        self,
        supabase_service: SupabaseService | None = None,
        llm_service: LLMService | None = None,
    ) -> None:
        self.supabase_service = supabase_service or SupabaseService()
        self.llm_service = llm_service or LLMService()

        # ✅ LangChain Embeddings
        self.embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )

        # ✅ LangChain Vector Store
        self.vector_store = SupabaseVectorStore(
            client=self.supabase_service.client,
            embedding=self.embeddings,
            table_name=settings.supabase_chunks_table,
            query_name=settings.supabase_match_function,
        )

        self.retriever = self.vector_store.as_retriever(
            search_kwargs={"k": settings.default_top_k}
        )

    def run(self, payload: dict[str, Any], top_k: int | None = None) -> dict[str, Any]:
        query = str(payload.get("query", "")).strip()
        document_id = payload.get("document_id")

        needs_report = bool(payload.get("needs_report"))
        needs_analysis = bool(payload.get("needs_analysis"))

        if not query:
            return self._error("no_query", "I could not determine the question to answer.")

        # 🔥 STEP 1: retrieval query rewrite (SAME)
        retrieval_query = self._build_retrieval_query(
            query=query,
            needs_report=needs_report,
            needs_analysis=needs_analysis,
        )

        # 🔥 STEP 2: LangChain retrieval
        docs = self.vector_store.similarity_search(
            retrieval_query,
            k=settings.default_top_k,
            filter={"document_id": document_id} if document_id else None,
        )

        if not docs:
            return self._error(
                "no_context",
                "I could not find relevant context to answer this question.",
                document_id=document_id,
            )

        # convert docs → matches (SAME format)
        matches = [
            {
                "content": d.page_content,
                "metadata": d.metadata,
            }
            for d in docs
        ]

        # 🔥 STEP 3: context build (SAME)
        context = self._format_context(matches)

        if not context:
            return self._error(
                "no_context",
                "I could not build usable context from retrieved chunks.",
                document_id=document_id,
                chunks=matches,
            )

        # 🔥 STEP 4: LLM call (SAME)
        messages = build_rag_prompt(query=query, context=context)
        llm_output = self.llm_service.llm.invoke(messages).content

        cleaned = self._clean_response(llm_output)

        if not cleaned:
            cleaned = self._build_grounded_fallback(query=query, context=context)

        return {
            "status": "ok",
            "content": cleaned,
            "sources": self._build_sources(document_id, matches),
            "chunks": matches,
        }

    # =========================
    # SAME LOGIC BELOW
    # =========================

    def _build_retrieval_query(
        self,
        query: str,
        needs_report: bool,
        needs_analysis: bool,
    ) -> str:
        q = query.lower().strip()

        if needs_report:
            return f"{q} key metrics trends summary findings insights"

        if needs_analysis:
            return f"{q} trends comparisons statistics patterns"

        return q

    def _error(self, status: str, message: str, document_id: str | None = None, chunks=None):
        return {
            "status": status,
            "content": message,
            "sources": [f"document://{document_id}"] if document_id else [],
            "chunks": chunks or [],
        }

    def _build_sources(self, document_id: str | None, matches: list[dict[str, Any]]) -> list[str]:
        sources = []

        if document_id:
            sources.append(f"document://{document_id}")

        for item in matches:
            metadata = item.get("metadata") or {}
            source_path = metadata.get("source_path")
            if source_path and source_path not in sources:
                sources.append(source_path)

        return sources

    @staticmethod
    def _format_context(matches, max_chars: int = 4000):
        parts = []
        total = 0

        for item in matches:
            content = str(item.get("content", "")).strip()
            if not content:
                continue

            if total + len(content) > max_chars:
                break

            parts.append(content)
            total += len(content)

        return "\n\n".join(parts).strip()

    @staticmethod
    def _clean_response(value):
        if not value:
            return ""

        text = str(value).strip()

        if text.startswith("```"):
            lines = text.splitlines()
            if len(lines) >= 3:
                text = "\n".join(lines[1:-1]).strip()

        return text[:2000]

    @staticmethod
    def _build_grounded_fallback(query: str, context: str) -> str:
        preview = " ".join(context.split()[:80])
        return f"I found relevant context for '{query}'. Summary: {preview}"