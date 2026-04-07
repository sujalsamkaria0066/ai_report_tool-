from __future__ import annotations

from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class LLMConfigurationError(RuntimeError):
    pass


class LLMService:
    """LangChain-based Groq LLM service."""

    DEFAULT_SYSTEM_PROMPT = (
        "You are a careful assistant. Follow the provided instructions exactly "
        "and return output in the requested format."
    )

    def __init__(self) -> None:
        if not settings.groq_api_key:
            raise LLMConfigurationError("GROQ_API_KEY is missing.")

        self.model_name = settings.groq_model

        self.llm = ChatGroq(
            model=self.model_name,
            api_key=settings.groq_api_key,
            temperature=0.2,
        )

    # =========================
    # TEXT GENERATION
    # =========================

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1200,
    ) -> str:
        text_prompt = str(prompt or "").strip()
        if not text_prompt:
            logger.warning("LLM generate called with empty prompt.")
            return ""

        try:
            messages = [
                SystemMessage(content=system_prompt or self.DEFAULT_SYSTEM_PROMPT),
                HumanMessage(content=text_prompt),
            ]

            response = self.llm.invoke(messages)

            content = str(response.content or "").strip()

            if not content:
                logger.warning("LLM returned empty content | model=%s", self.model_name)

            return content

        except Exception as exc:
            logger.warning("LLM generate failed | model=%s error=%s", self.model_name, exc)
            return ""

    # =========================
    # JSON GENERATION
    # =========================

    def generate_json(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 1200,
    ) -> str:
        text_prompt = str(prompt or "").strip()
        if not text_prompt:
            logger.warning("LLM generate_json called with empty prompt.")
            return ""

        try:
            messages = [
                SystemMessage(content=system_prompt or self.DEFAULT_SYSTEM_PROMPT),
                HumanMessage(content=text_prompt),
            ]

            response = self.llm.invoke(messages)

            content = str(response.content or "").strip()

            if not content:
                logger.warning("LLM returned empty JSON content | model=%s", self.model_name)

            return content

        except Exception as exc:
            logger.warning("LLM generate_json failed | model=%s error=%s", self.model_name, exc)
            return ""