from __future__ import annotations

from typing import Any

from app.prompts.chat_prompt import build_chat_prompt
from app.services.llm_service import LLMService


class ChatAgent:
    def __init__(
        self,
        llm_service: LLMService | None = None,
    ) -> None:
        self.llm_service = llm_service or LLMService()

    def run(self, payload: dict[str, Any]) -> str:
        if not isinstance(payload, dict) or not payload:
            return ""

        query = str(payload.get("query", "")).strip()
        if not query:
            return ""

        conversation_history = payload.get("messages") or payload.get("chat_history") or []
        rag_output = payload.get("rag_output") or {}
        document_context = self._extract_document_context(rag_output)

        prompt = build_chat_prompt(
            user_query=query,
            conversation_history=conversation_history,
            document_context=document_context,
        )

        return self._call_llm(prompt).strip()

    def _call_llm(self, prompt: str) -> str:
        try:
            if hasattr(self.llm_service, "generate_text"):
                result = self.llm_service.generate_text(prompt)
                return self._normalize_result(result)

            if hasattr(self.llm_service, "generate"):
                result = self.llm_service.generate(prompt)
                return self._normalize_result(result)

            if hasattr(self.llm_service, "invoke"):
                result = self.llm_service.invoke(prompt)
                return self._normalize_result(result)

            if hasattr(self.llm_service, "run"):
                result = self.llm_service.run(prompt)
                return self._normalize_result(result)

        except Exception:
            pass

        return "I’m here and ready to help. Tell me what you’d like to do."

    def _extract_document_context(self, rag_output: Any) -> str:
        if isinstance(rag_output, dict):
            content = rag_output.get("content", "")
            return str(content or "").strip()[:4000]

        return str(rag_output or "").strip()[:4000]

    @staticmethod
    def _normalize_result(result: Any) -> str:
        if result is None:
            return ""

        if hasattr(result, "content"):
            return str(result.content).strip()

        return str(result).strip()