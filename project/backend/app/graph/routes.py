from dataclasses import dataclass, field

from app.schemas.route_schema import RouteType


@dataclass(frozen=True)
class GraphRoutes:
    """Base route-to-node transitions for orchestration.

    Important:
    - download_report must NOT regenerate another report.
    - It should only go through formatter.
    - Formatter must use the exact latest generated report from state.
    """

    route_map: dict[RouteType, list[str]] = field(
        default_factory=lambda: {
            "chat": ["rag", "chat", "formatter"],
            "rag_only": ["rag", "formatter"],
            "analysis_only": ["analysis", "formatter"],
            "chart_only": ["analysis", "chart", "formatter"],
            "report_only": ["rag", "analysis", "report", "formatter"],
            "hybrid": ["rag", "analysis", "chart", "report", "formatter"],
            "download_report": ["formatter"],
        }
    )

    def get_path(self, route: RouteType) -> list[str]:
        return list(self.route_map[route])