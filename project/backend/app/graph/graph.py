from langgraph.graph import StateGraph, END

# 🔥 IMPORT SAME RAKH
from app.graph.state import GraphState
from app.graph.routes import GraphRoutes
from app.agents.router_agent import RouterAgent
from app.agents.rag_agent import RagAgent
from app.agents.analysis_agent import AnalysisAgent
from app.agents.chart_agent import ChartAgent
from app.agents.report_agent import ReportAgent
from app.agents.formatter_agent import FormatterAgent
from app.agents.chat_agent import ChatAgent


# =========================
# GRAPH BUILDER
# =========================

class GraphBuilder:

    def __init__(self):
        self.routes = GraphRoutes()

        self.router_agent = RouterAgent()
        self.rag_agent = RagAgent()
        self.analysis_agent = AnalysisAgent()
        self.chart_agent = ChartAgent()
        self.report_agent = ReportAgent()
        self.formatter_agent = FormatterAgent()
        self.chat_agent = ChatAgent()

    def _start_step(self, state: GraphState, step: str) -> None:
        state.current_step = step
        state.step_status[step] = "running"
        state.execution_notes.append(f"{step} started")

    def _complete_step(self, state: GraphState, step: str) -> None:
        state.current_step = step
        state.step_status[step] = "completed"
        state.execution_notes.append(f"{step} completed")

    def _validate_stage_output(self, state: GraphState, stage: str, output) -> None:
        validation = {
            "stage": stage,
            "valid": True,
            "warnings": [],
        }

        if stage == "rag":
            if not isinstance(output, dict):
                validation["valid"] = False
                validation["warnings"].append("RAG output is not a dictionary.")
            else:
                if not str(output.get("content", "")).strip():
                    validation["warnings"].append("RAG output contains empty content.")
                if output.get("status") == "no_context":
                    validation["warnings"].append("RAG returned no grounded context.")

        elif stage == "analysis":
            if not isinstance(output, dict):
                validation["valid"] = False
                validation["warnings"].append("Analysis output is not a dictionary.")
            else:
                summary = output.get("summary")
                if not isinstance(summary, dict):
                    validation["warnings"].append("Analysis summary is missing or malformed.")
                if output.get("status") == "no_data":
                    validation["warnings"].append("Analysis ran without table data.")

        elif stage == "chart":
            if not isinstance(output, list):
                validation["valid"] = False
                validation["warnings"].append("Chart output is not a list.")
            elif not output:
                validation["warnings"].append("Chart stage produced no charts.")

        elif stage == "report":
            if output is None:
                validation["valid"] = False
                validation["warnings"].append("Report output is missing.")
            else:
                title = getattr(output, "title", "") if hasattr(output, "title") else ""
                summary = getattr(output, "summary", "") if hasattr(output, "summary") else ""
                if not str(title).strip():
                    validation["warnings"].append("Report title is empty.")
                if not str(summary).strip():
                    validation["warnings"].append("Report summary is empty.")

        state.validation_result[stage] = validation
        if validation["warnings"]:
            state.execution_notes.append(
                f"{stage} validation: {'; '.join(validation['warnings'])}"
            )

    def _build_planner_output(self, route_result) -> dict[str, object]:
        step_map = {
            "rag": "retrieve",
            "analysis": "analyze",
            "chart": "chart",
            "report": "report",
            "formatter": "format",
            "chat": "chat",
        }
        route_steps = list(route_result.steps or [])
        planner_steps = [step_map[step] for step in route_steps if step in step_map]
        return {
            "mode": "dynamic",
            "route": route_result.route,
            "steps": planner_steps,
            "node_steps": route_steps,
            "current_step": planner_steps[0] if planner_steps else "format",
            "confidence": route_result.confidence,
            "reason": route_result.reason,
            "needs": {
                "retrieval": bool(route_result.needs_rag),
                "analysis": bool(route_result.needs_analysis),
                "chart": bool(route_result.needs_chart),
                "report": bool(route_result.needs_report),
                "download": bool(route_result.needs_download),
            },
        }

    def _planner_steps_to_nodes(self, planner_steps) -> list[str]:
        step_map = {
            "retrieve": "rag",
            "analyze": "analysis",
            "chart": "chart",
            "report": "report",
            "format": "formatter",
            "chat": "chat",
        }

        nodes: list[str] = []
        for step in planner_steps or []:
            node = step_map.get(str(step).strip().lower())
            if node and node not in nodes:
                nodes.append(node)
        return nodes

    def _fallback_execution_path(self, state: GraphState) -> list[str]:
        if state.route == "chat":
            return ["chat", "formatter"]
        if state.route == "download_report":
            return ["formatter"]

        try:
            return list(self.routes.get_path(state.route))
        except Exception:
            return ["formatter"]

    def _resolved_execution_path(self, state: GraphState) -> list[str]:
        planner = state.planner_output or {}
        planner_nodes = self._planner_steps_to_nodes(planner.get("steps") or [])

        if planner_nodes:
            if planner_nodes[-1] != "formatter":
                planner_nodes.append("formatter")
            state.execution_notes.append(
                f"planner execution path: {' -> '.join(planner_nodes)}"
            )
            return planner_nodes

        fallback_nodes = self._fallback_execution_path(state)
        state.execution_notes.append(
            f"fallback execution path: {' -> '.join(fallback_nodes)}"
        )
        return fallback_nodes

    def _has_numeric_analysis(self, state: GraphState) -> bool:
        analysis = state.analysis_output if isinstance(state.analysis_output, dict) else {}
        summary = analysis.get("summary", {}) if isinstance(analysis, dict) else {}
        numeric_fields = summary.get("numeric_fields", []) if isinstance(summary, dict) else []
        return bool(numeric_fields)

    def _has_grounded_context(self, state: GraphState) -> bool:
        rag_output = state.rag_output if isinstance(state.rag_output, dict) else {}
        rag_content = str(rag_output.get("content", "") or "").strip() if isinstance(rag_output, dict) else ""
        rag_ok = bool(rag_content) and str(rag_output.get("status", "")).lower() == "ok"

        analysis = state.analysis_output if isinstance(state.analysis_output, dict) else {}
        summary = analysis.get("summary", {}) if isinstance(analysis, dict) else {}
        readable_tables = summary.get("readable_table_count", 0) if isinstance(summary, dict) else 0
        analysis_ok = str(analysis.get("status", "")).lower() == "ok" and bool(readable_tables)

        return rag_ok or analysis_ok

    def _mark_step_skipped(self, state: GraphState, step: str, reason: str) -> None:
        state.current_step = step
        state.step_status[step] = "skipped"
        state.execution_notes.append(f"{step} skipped: {reason}")

    def _should_skip_step(self, state: GraphState, node_name: str) -> str | None:
        if node_name == "chart" and not self._has_numeric_analysis(state):
            return "no numeric analysis data available"

        if node_name == "report" and not self._has_grounded_context(state):
            return "no grounded context available for report generation"

        return None

    def _node_map(self) -> dict[str, object]:
        return {
            "rag": self.rag_node,
            "analysis": self.analysis_node,
            "chart": self.chart_node,
            "report": self.report_node,
            "formatter": self.formatter_node,
            "chat": self.chat_node,
        }

    def execute(self, state: GraphState) -> GraphState:
        state = self.router_node(state)

        for node_name in self._resolved_execution_path(state):
            reason = self._should_skip_step(state, node_name)
            if reason:
                self._mark_step_skipped(state, node_name, reason)
                continue

            node = self._node_map().get(node_name)
            if node is None:
                state.execution_notes.append(f"unknown node skipped: {node_name}")
                continue

            state = node(state)

        return state

    # =========================
    # NODE FUNCTIONS (SAME LOGIC)
    # =========================

    def router_node(self, state: GraphState) -> GraphState:
        self._start_step(state, "router")
        result = self.router_agent.run(
            query=state.user_query,
            has_document=bool(state.document_id),
        )
        state.route = result.route
        state.router_output = result.model_dump()
        state.planner_output = self._build_planner_output(result)
        self._complete_step(state, "router")
        return state

    def rag_node(self, state: GraphState) -> GraphState:
        self._start_step(state, "rag")
        router = state.router_output or {}

        state.rag_output = self.rag_agent.run({
            "query": state.user_query,
            "document_id": state.document_id,
            "route": state.route,
            **router
        })

        self._validate_stage_output(state, "rag", state.rag_output)
        self._complete_step(state, "rag")
        return state

    def chat_node(self, state: GraphState) -> GraphState:
        self._start_step(state, "chat")
        state.chat_output = self.chat_agent.run({
            "query": state.user_query,
            "route": state.route,
            "rag_output": state.rag_output,
        })
        self._complete_step(state, "chat")
        return state

    def analysis_node(self, state: GraphState) -> GraphState:
        self._start_step(state, "analysis")
        state.analysis_output = self.analysis_agent.run({
            "query": state.user_query,
            "rag_output": state.rag_output,
            "tables": state.tables,
        })
        self._validate_stage_output(state, "analysis", state.analysis_output)
        self._complete_step(state, "analysis")
        return state

    def chart_node(self, state: GraphState) -> GraphState:
        self._start_step(state, "chart")
        state.chart_output = self.chart_agent.run({
            "query": state.user_query,
            "analysis": state.analysis_output,
            "tables": state.tables,
        })
        self._validate_stage_output(state, "chart", state.chart_output)
        self._complete_step(state, "chart")
        return state

    def report_node(self, state: GraphState) -> GraphState:
        self._start_step(state, "report")
        report = self.report_agent.run({
            "query": state.user_query,
            "route": state.route,
            "analysis": state.analysis_output,
            "charts": state.chart_output,
            "rag_output": state.rag_output,
            "latest_report": state.latest_report,
        })

        state.report_output = report
        state.latest_report = report
        self._validate_stage_output(state, "report", state.report_output)
        self._complete_step(state, "report")
        return state

    def formatter_node(self, state: GraphState) -> GraphState:
        self._start_step(state, "formatter")
        formatted = self.formatter_agent.run({
            "query": state.user_query,
            "route": state.route,
            "document_id": state.document_id,
            "router_output": state.router_output,
            "rag_output": state.rag_output,
            "analysis_output": state.analysis_output,
            "chat": state.chat_output,
            "chat_output": state.chat_output,
            "report": state.latest_report,
            "latest_report": state.latest_report,
            "report_output": state.report_output,
            "charts": state.chart_output,
            "chart_output": state.chart_output,
            "tables": state.tables,
            "sources": state.sources,
            "errors": state.errors,
        })
        state.formatter_output = formatted
        self._complete_step(state, "formatter")
        return state

    # =========================
    # ROUTING (FIXED)
    # =========================

    def route_decider(self, state: GraphState):
        route = state.route

        if route == "download_report":
            return "formatter"

        if route == "chat":
            return "chat"

        if route == "rag_only":
            return "rag"

        if route == "analysis_only":
            return "analysis"

        if route == "chart_only":
            return "analysis"

        if route == "report_only":
            return "rag"

        if route == "hybrid":
            return "rag"

        return "formatter"

    # =========================
    # GRAPH BUILD
    # =========================

    def build(self):

        builder = StateGraph(GraphState)

        # NODES
        builder.add_node("router", self.router_node)
        builder.add_node("rag", self.rag_node)
        builder.add_node("analysis", self.analysis_node)
        builder.add_node("chart", self.chart_node)
        builder.add_node("report", self.report_node)
        builder.add_node("formatter", self.formatter_node)
        builder.add_node("chat", self.chat_node)

        # ENTRY
        builder.set_entry_point("router")

        # CONDITIONAL ROUTING (FIXED)
        builder.add_conditional_edges(
            "router",
            self.route_decider,
            {
                "chat": "chat",
                "rag_only": "rag",
                "analysis_only": "analysis",
                "chart_only": "analysis",
                "report_only": "rag",
                "hybrid": "rag",
                "formatter": "formatter",
            }
        )

        # =========================
        # FLOW EDGES (FINAL FIXED)
        # =========================

        # RAG
        builder.add_edge("rag", "analysis")
        builder.add_edge("rag", "formatter")

        # ANALYSIS
        builder.add_edge("analysis", "chart")
        builder.add_edge("analysis", "report")
        builder.add_edge("analysis", "formatter")

        # CHART
        builder.add_edge("chart", "report")
        builder.add_edge("chart", "formatter")

        # REPORT
        builder.add_edge("report", "formatter")

        # CHAT
        builder.add_edge("chat", "formatter")

        # END
        builder.add_edge("formatter", END)

        return builder.compile()


class ControlledExecutionGraph:
    """Planner-aware executor that reuses existing nodes and keeps the compiled graph as fallback."""

    def __init__(self, builder: GraphBuilder):
        self.builder = builder
        self.fallback_graph = builder.build()

    def invoke(
        self,
        query: str,
        document_id: str | None = None,
        tables=None,
        sources=None,
        saved_report=None,
    ) -> GraphState:
        state = GraphState(
            user_query=query,
            document_id=document_id,
            tables=list(tables or []),
            sources=list(sources or []),
            latest_report=saved_report,
            latest_report_query=query if saved_report is not None else None,
            latest_report_document_id=document_id if saved_report is not None else None,
        )

        try:
            return self.builder.execute(state)
        except Exception as exc:
            state.errors.append(f"planner_executor_failed: {exc}")
            state.execution_notes.append("executor fallback: compiled graph")
            return self.fallback_graph.invoke(state)


def build_graph(**overrides):
    builder = GraphBuilder()

    for attr, value in overrides.items():
        if value is None:
            continue
        if hasattr(builder, attr):
            setattr(builder, attr, value)

    return ControlledExecutionGraph(builder)
