from __future__ import annotations

import json
from typing import Any


def build_chat_prompt(
    user_query: str,
    conversation_history: list[dict[str, Any]] | None = None,
    document_context: str = "",
) -> str:
    history = conversation_history or []

    safe_history = []
    for item in history[-8:]:
        if not isinstance(item, dict):
            continue

        role = str(item.get("role", "")).strip().lower()
        content = str(item.get("content", "")).strip()

        if role not in {"user", "assistant"} or not content:
            continue

        safe_history.append(
            {
                "role": role,
                "content": content[:1000],
            }
        )

    history_text = json.dumps(safe_history, ensure_ascii=False, indent=2)
    context_text = str(document_context or "").strip()[:4000]
    query_text = str(user_query or "").strip()

    return f"""
You are a helpful conversational assistant for a document-based AI report tool.

Your role:
- Handle normal conversation naturally
- Answer simple document-related questions clearly
- Guide the user on what the system can do
- Help the user move toward report, chart, or analysis workflows when relevant

Important:
- Do NOT generate a full formal report
- Do NOT generate chart JSON
- Do NOT act like the dedicated report generator
- If the user asks for a report, charts, or deep analysis, respond briefly and helpfully, but do not generate the full report content here
- Keep responses natural, short, and useful

Behavior rules:
- Treat greetings like "hi", "hlo", "hello", "hey" as normal greetings
- Do NOT correct spelling
- Do NOT say "you might have meant"
- Support Hinglish / Hindi-English naturally
- If the user asks about the uploaded document, use the provided document context
- Do NOT invent facts outside the provided document context
- If context is missing, clearly say so
- Return plain text only
- Do NOT return JSON
- Do NOT use markdown code fences

User query:
{query_text}

Conversation history:
{history_text}

Document context:
{context_text if context_text else "No document context available."}

Now write the best natural assistant reply.
""".strip()