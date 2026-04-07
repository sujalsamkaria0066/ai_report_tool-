from __future__ import annotations

import json
import re
from typing import Any

from app.prompts.router_prompt import ROUTER_PROMPT
from app.schemas.route_schema import RouteNeeds, RouteResponse, RouteType
from app.services.llm_service import LLMService


class RuleBasedRouterAgent:
    """Fallback-only rule-based router used when LLM routing fails."""

    RAG_KEYWORDS = (
        "summary", "summarize", "summarise", "explain", "document", "docs",
        "pdf", "file", "attached", "upload", "uploaded", "what does this say",
        "extract", "overview", "context",
    )
    ANALYSIS_KEYWORDS = (
        "analyze", "analyse", "analysis", "compare", "stats", "statistics",
        "trend", "trends", "highest", "lowest", "average", "mean", "insights",
        "pattern", "patterns", "breakdown", "performance", "growth",
    )
    CHART_KEYWORDS = (
        "chart", "charts", "graph", "graphs", "plot", "visualize", "visualise",
        "visualization", "dashboard",
    )
    REPORT_KEYWORDS = (
        "report", "reports", "detailed report", "executive summary", "findings",
        "recommendations", "conclusion", "writeup", "business report",
    )

    # Keep these focused and strict so random “save/send” phrasing does not trigger download.
    DOWNLOAD_KEYWORDS = (
        "download",
        "download report",
        "download pdf",
        "report download",
        "export",
        "export pdf",
        "save as pdf",
        "give me pdf",
        "make pdf",
        "pdf bana do",
        "pdf de do",
        "is report ko pdf me de do",
        "is report ko download karna hai",
        "mujhe report file me chahiye",
        "give me the report file",
        "downloadable report",
        "export this report",
        "download this report",
    )

    REPORT_REFERENCE_HINTS = (
        "this report",
        "is report",
        "ye report",
        "current report",
        "latest report",
        "generated report",
        "banayi hui report",
        "jo report bani thi",
        "last report",
        "previous report",
        "isko download",
        "isko pdf",
    )

    DOCUMENT_HINTS = (
        "this pdf", "this file", "this document", "attached file",
        "uploaded file", "uploaded document", "from the document",
        "based on this file", "using this file",
    )

    SMALL_TALK_PATTERNS = (
        "hi", "hello", "hey", "thanks", "thank you", "who are you",
        "what can you do", "help",
    )

    def run(self, query: str, has_document: bool = False) -> RouteResponse:
        normalized = self._normalize(query)

        route = self._classify(normalized, has_document=has_document)
        requires_document = self._requires_document(
            query=normalized,
            route=route,
            has_document=has_document,
        )
        confidence = self._estimate_confidence(normalized, route, has_document=has_document)
        steps = self._steps_for_route(
            route=route,
            requires_document=requires_document,
            has_document=has_document,
        )
        response_mode = self._response_mode(route)
        reason = self._build_reason(
            query=normalized,
            route=route,
            requires_document=requires_document,
            has_document=has_document,
        )

        return RouteResponse(
            route=route,
            confidence=confidence,
            requires_document=requires_document,
            response_mode=response_mode,
            needs_rag="rag" in steps,
            needs_analysis="analysis" in steps,
            needs_chart="chart" in steps,
            needs_report="report" in steps,
            needs_download=(route == "download_report"),
            needs=RouteNeeds(
                retrieval="rag" in steps,
                analysis="analysis" in steps,
                chart="chart" in steps,
                report="report" in steps,
                download=(route == "download_report"),
            ),
            steps=steps,
            reason=reason,
        )

    def _classify(self, query: str, has_document: bool = False) -> RouteType:
        if self._is_small_talk(query):
            return "chat"

        rag_score = self._score(query, self.RAG_KEYWORDS)
        analysis_score = self._score(query, self.ANALYSIS_KEYWORDS)
        chart_score = self._score(query, self.CHART_KEYWORDS)
        report_score = self._score(query, self.REPORT_KEYWORDS)
        download_score = self._score(query, self.DOWNLOAD_KEYWORDS)
        report_ref_score = self._score(query, self.REPORT_REFERENCE_HINTS)
        document_score = self._score(query, self.DOCUMENT_HINTS)

        if has_document:
            rag_score += 1
            document_score += 1

        # Strict download detection:
        # only when the user explicitly asks for download/export/pdf
        # AND the request clearly refers to a report.
        if download_score > 0 and (report_ref_score > 0 or report_score > 0):
            return "download_report"

        if report_score > 0 and (chart_score > 0 or analysis_score > 0):
            return "hybrid"

        if report_score > 0:
            return "report_only"

        if chart_score > 0 and (analysis_score > 0 or rag_score > 0 or document_score > 0):
            return "chart_only"

        if chart_score > 0:
            return "chart_only"

        if analysis_score > 0:
            return "analysis_only"

        if rag_score > 0 or document_score > 0 or has_document:
            return "rag_only"

        return "chat"

    def _requires_document(self, query: str, route: RouteType, has_document: bool = False) -> bool:
        # Downloading an already-generated report should not force document dependency.
        if route == "download_report":
            return False

        if has_document and not self._is_small_talk(query):
            return True

        return (
            self._contains_any(query, self.DOCUMENT_HINTS)
            or self._contains_any(query, ("pdf", "file", "document", "docs", "attached", "uploaded"))
        )

    def _estimate_confidence(self, query: str, route: RouteType, has_document: bool = False) -> float:
        if self._is_small_talk(query):
            return 0.95

        rag_score = self._score(query, self.RAG_KEYWORDS)
        analysis_score = self._score(query, self.ANALYSIS_KEYWORDS)
        chart_score = self._score(query, self.CHART_KEYWORDS)
        report_score = self._score(query, self.REPORT_KEYWORDS)
        download_score = self._score(query, self.DOWNLOAD_KEYWORDS)
        report_ref_score = self._score(query, self.REPORT_REFERENCE_HINTS)
        document_score = self._score(query, self.DOCUMENT_HINTS)

        if has_document:
            rag_score += 1
            document_score += 1

        route_strength = {
            "chat": 0,
            "rag_only": rag_score + document_score,
            "analysis_only": analysis_score + min(document_score, 1),
            "chart_only": chart_score + min(analysis_score, 1) + min(document_score, 1),
            "report_only": report_score + min(rag_score, 1) + min(analysis_score, 1),
            "hybrid": report_score + chart_score + analysis_score + min(rag_score, 1),
            "download_report": download_score + max(report_ref_score, report_score),
        }

        selected = route_strength.get(route, 0)
        competing = max(v for k, v in route_strength.items() if k != route)

        if selected >= 3 and selected > competing:
            return 0.90
        if selected >= 2:
            return 0.80
        if selected == 1 and selected > competing:
            return 0.68
        return 0.58

    def _response_mode(self, route: RouteType) -> str:
        if route == "chat":
            return "text"
        if route == "chart_only":
            return "chart_only"
        if route == "report_only":
            return "report_only"
        if route == "hybrid":
            return "report_with_chart"
        if route == "download_report":
            return "file_ready"
        return "structured"

    def _steps_for_route(
        self,
        route: RouteType,
        requires_document: bool,
        has_document: bool = False,
    ) -> list[str]:
        needs_doc_context = requires_document or has_document

        if route == "chat":
            return ["formatter"]

        if route == "rag_only":
            return ["rag", "formatter"]

        if route == "analysis_only":
            if needs_doc_context:
                return ["rag", "analysis", "formatter"]
            return ["analysis", "formatter"]

        if route == "chart_only":
            if needs_doc_context:
                return ["rag", "analysis", "chart", "formatter"]
            return ["analysis", "chart", "formatter"]

        if route == "report_only":
            if needs_doc_context:
                return ["rag", "analysis", "report", "formatter"]
            return ["analysis", "report", "formatter"]

        if route == "hybrid":
            if needs_doc_context:
                return ["rag", "analysis", "chart", "report", "formatter"]
            return ["analysis", "chart", "report", "formatter"]

        # IMPORTANT:
        # Do NOT regenerate report on download route.
        # Download must use the exact already-generated report from state.
        if route == "download_report":
            return ["formatter"]

        return ["formatter"]

    def _build_reason(
        self,
        query: str,
        route: RouteType,
        requires_document: bool,
        has_document: bool = False,
    ) -> str:
        parts = [f"Fallback router selected route '{route}'"]

        if self._is_small_talk(query):
            parts.append("casual conversation detected")
        if requires_document:
            parts.append("document/file reference detected")
        if has_document and route != "download_report" and not self._is_small_talk(query):
            parts.append("uploaded document context available")
        if self._contains_any(query, self.DOWNLOAD_KEYWORDS):
            parts.append("download/export intent detected")
        if self._contains_any(query, self.REPORT_REFERENCE_HINTS):
            parts.append("existing report reference detected")
        if self._contains_any(query, self.REPORT_KEYWORDS):
            parts.append("report intent detected")
        if self._contains_any(query, self.CHART_KEYWORDS):
            parts.append("chart intent detected")
        if self._contains_any(query, self.ANALYSIS_KEYWORDS):
            parts.append("analysis intent detected")
        if self._contains_any(query, self.RAG_KEYWORDS):
            parts.append("retrieval/context intent detected")

        return "; ".join(parts) + "."

    def _score(self, query: str, keywords: tuple[str, ...]) -> int:
        return sum(1 for keyword in keywords if self._matches(query, keyword))

    def _contains_any(self, query: str, keywords: tuple[str, ...]) -> bool:
        return any(self._matches(query, keyword) for keyword in keywords)

    def _matches(self, query: str, keyword: str) -> bool:
        keyword = keyword.strip().lower()
        if " " in keyword:
            return keyword in query
        return bool(re.search(rf"\b{re.escape(keyword)}\b", query))

    def _is_small_talk(self, query: str) -> bool:
        cleaned = query.strip().rstrip("!.?")
        return cleaned in self.SMALL_TALK_PATTERNS

    def _normalize(self, query: str) -> str:
        query = query.lower().strip()
        query = re.sub(r"\s+", " ", query)
        return query


class RouterAgent:
    """LLM-first semantic router with rules only as a fallback."""

    def __init__(self, llm_service: LLMService | None = None) -> None:
        self.rule_router = RuleBasedRouterAgent()
        self.llm_service = llm_service or LLMService()

    def run(self, query: str, has_document: bool = False) -> RouteResponse:
        llm_result = self._run_llm_router(query=query, has_document=has_document)
        if llm_result is not None:
            return self._sanitize_route_response(llm_result, has_document=has_document)

        rule_result = self.rule_router.run(query=query, has_document=has_document)
        return self._sanitize_route_response(rule_result, has_document=has_document)

    def _run_llm_router(self, query: str, has_document: bool = False) -> RouteResponse | None:
        try:
            prompt = (
                f"{ROUTER_PROMPT}\n\n"
                f"Document Available: {'yes' if has_document else 'no'}\n\n"
                f"User Query:\n{query.strip()}"
            )

            raw_response = self.llm_service.generate_json(prompt)
        except Exception:
            return None

        parsed = self._safe_parse_json(raw_response)
        if parsed is None:
            return None

        normalized = self._normalize_llm_payload(parsed, has_document=has_document)

        try:
            return RouteResponse(**normalized)
        except Exception:
            return None

    def _normalize_llm_payload(self, parsed: dict[str, Any], has_document: bool) -> dict[str, Any]:
        route = parsed.get("route", "chat")
        valid_routes = {
            "chat",
            "rag_only",
            "analysis_only",
            "chart_only",
            "report_only",
            "hybrid",
            "download_report",
        }
        if route not in valid_routes:
            route = "chat"

        # download_report should not auto-force document dependency
        if route == "download_report":
            requires_document = False
        else:
            requires_document = bool(parsed.get("requires_document", has_document))

        steps = parsed.get("steps")
        if not isinstance(steps, list) or not all(isinstance(item, str) for item in steps):
            steps = self._default_steps_for_route(
                route=route,
                requires_document=requires_document,
                has_document=has_document,
            )

        steps = self._dedupe_steps(steps)

        confidence = parsed.get("confidence", 0.78)
        try:
            confidence = float(confidence)
        except Exception:
            confidence = 0.78
        confidence = max(0.0, min(1.0, confidence))

        response_mode = parsed.get("response_mode")
        valid_modes = {
            "text",
            "structured",
            "chart_only",
            "report_only",
            "report_with_chart",
            "file_ready",
        }
        if response_mode not in valid_modes:
            response_mode = self._default_response_mode(route)

        needs_rag = parsed.get("needs_rag")
        if not isinstance(needs_rag, bool):
            needs_rag = "rag" in steps

        needs_analysis = parsed.get("needs_analysis")
        if not isinstance(needs_analysis, bool):
            needs_analysis = "analysis" in steps

        needs_chart = parsed.get("needs_chart")
        if not isinstance(needs_chart, bool):
            needs_chart = "chart" in steps

        needs_report = parsed.get("needs_report")
        if not isinstance(needs_report, bool):
            needs_report = "report" in steps

        needs_download = parsed.get("needs_download")
        if not isinstance(needs_download, bool):
            needs_download = route == "download_report"

        parsed_needs = parsed.get("needs")
        if isinstance(parsed_needs, dict):
            normalized_needs = {
                "retrieval": bool(parsed_needs.get("retrieval", "rag" in steps)),
                "analysis": bool(parsed_needs.get("analysis", "analysis" in steps)),
                "chart": bool(parsed_needs.get("chart", "chart" in steps)),
                "report": bool(parsed_needs.get("report", "report" in steps)),
                "download": bool(parsed_needs.get("download", route == "download_report")),
            }
        else:
            normalized_needs = {
                "retrieval": needs_rag,
                "analysis": needs_analysis,
                "chart": needs_chart,
                "report": needs_report,
                "download": needs_download,
            }

        reason = str(parsed.get("reason") or f"LLM router selected route '{route}'.").strip()

        return {
            "route": route,
            "confidence": confidence,
            "requires_document": requires_document,
            "response_mode": response_mode,
            "needs_rag": needs_rag,
            "needs_analysis": needs_analysis,
            "needs_chart": needs_chart,
            "needs_report": needs_report,
            "needs_download": needs_download,
            "needs": normalized_needs,
            "steps": steps,
            "reason": reason,
        }

    def _sanitize_route_response(self, response: RouteResponse, has_document: bool = False) -> RouteResponse:
        route = response.route

        if route == "download_report":
            requires_document = False
        else:
            requires_document = bool(response.requires_document or has_document)

        default_steps = self._default_steps_for_route(
            route=route,
            requires_document=requires_document,
            has_document=has_document,
        )

        steps = response.steps or default_steps
        steps = self._dedupe_steps(steps)

        if route == "download_report":
            # Strict behavior:
            # do not regenerate report here.
            # downstream must use exact latest generated report from state.
            steps = ["formatter"]
            response.response_mode = "file_ready"

        elif route == "chart_only":
            if "analysis" not in steps:
                chart_idx = steps.index("chart") if "chart" in steps else len(steps)
                steps.insert(chart_idx, "analysis")
            if "chart" not in steps:
                steps.append("chart")
            if requires_document and "rag" not in steps:
                steps.insert(0, "rag")
            if "formatter" not in steps:
                steps.append("formatter")

            response.response_mode = "chart_only"

        elif route == "report_only":
            if "report" not in steps:
                steps.append("report")
            if "analysis" not in steps:
                report_idx = steps.index("report") if "report" in steps else len(steps)
                steps.insert(report_idx, "analysis")
            if requires_document and "rag" not in steps:
                steps.insert(0, "rag")
            if "formatter" not in steps:
                steps.append("formatter")

            response.response_mode = "report_only"

        elif route == "hybrid":
            if requires_document and "rag" not in steps:
                steps.insert(0, "rag")
            if "analysis" not in steps:
                steps.append("analysis")
            if "chart" not in steps:
                steps.append("chart")
            if "report" not in steps:
                steps.append("report")
            if "formatter" not in steps:
                steps.append("formatter")

            response.response_mode = "report_with_chart"

        elif route == "rag_only":
            steps = ["rag", "formatter"]
            response.response_mode = "structured"

        elif route == "analysis_only":
            if requires_document:
                steps = ["rag", "analysis", "formatter"]
            else:
                steps = ["analysis", "formatter"]
            response.response_mode = "structured"

        elif route == "chat":
            steps = ["formatter"]
            response.response_mode = "text"

        steps = self._dedupe_steps(steps)

        response.steps = steps
        response.requires_document = requires_document
        response.needs_rag = "rag" in steps
        response.needs_analysis = "analysis" in steps
        response.needs_chart = "chart" in steps
        response.needs_report = "report" in steps
        response.needs_download = route == "download_report"
        response.needs = RouteNeeds(
            retrieval=response.needs_rag,
            analysis=response.needs_analysis,
            chart=response.needs_chart,
            report=response.needs_report,
            download=response.needs_download,
        )

        if not response.reason:
            response.reason = f"Router selected route '{response.route}'."

        return response

    def _default_steps_for_route(
        self,
        route: str,
        requires_document: bool,
        has_document: bool = False,
    ) -> list[str]:
        needs_doc_context = requires_document or has_document

        if route == "chat":
            return ["formatter"]

        if route == "rag_only":
            return ["rag", "formatter"]

        if route == "analysis_only":
            return ["rag", "analysis", "formatter"] if needs_doc_context else ["analysis", "formatter"]

        if route == "chart_only":
            return ["rag", "analysis", "chart", "formatter"] if needs_doc_context else ["analysis", "chart", "formatter"]

        if route == "report_only":
            return ["rag", "analysis", "report", "formatter"] if needs_doc_context else ["analysis", "report", "formatter"]

        if route == "hybrid":
            return ["rag", "analysis", "chart", "report", "formatter"] if needs_doc_context else ["analysis", "chart", "report", "formatter"]

        # IMPORTANT:
        # download route should never regenerate another report.
        if route == "download_report":
            return ["formatter"]

        return ["formatter"]

    def _default_response_mode(self, route: str) -> str:
        if route == "chat":
            return "text"
        if route == "chart_only":
            return "chart_only"
        if route == "report_only":
            return "report_only"
        if route == "hybrid":
            return "report_with_chart"
        if route == "download_report":
            return "file_ready"
        return "structured"

    def _dedupe_steps(self, steps: list[str]) -> list[str]:
        seen = set()
        ordered: list[str] = []
        for step in steps:
            if step not in {"rag", "analysis", "chart", "report", "formatter"}:
                continue
            if step not in seen:
                seen.add(step)
                ordered.append(step)

        preferred_order = ["rag", "analysis", "chart", "report", "formatter"]
        return [step for step in preferred_order if step in ordered]

    @staticmethod
    def _safe_parse_json(raw: str) -> dict[str, Any] | None:
        text = str(raw or "").strip()
        if not text:
            return None

        text = text.strip()

        if text.startswith("```"):
            lines = text.splitlines()
            if len(lines) >= 3:
                text = "\n".join(lines[1:-1]).strip()

        if text.lower().startswith("json"):
            text = text[4:].strip()

        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, flags=re.DOTALL)
            if not match:
                return None

            candidate = match.group(0).strip()
            try:
                parsed = json.loads(candidate)
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
