import type { ChartSpec } from "../../lib/types";
import { BarChart } from "./bar-chart";
import { LineChart } from "./line-chart";
import { PieChart } from "./pie-chart";

type ChartRendererProps = {
  charts: ChartSpec[];
};

export function ChartRenderer({ charts }: ChartRendererProps) {
  if (!charts || charts.length === 0) return null;

  return (
    <section style={{ display: "grid", gap: 14 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <h3
          style={{
            margin: 0,
            fontSize: 16,
            fontWeight: 700,
            color: "#0f172a",
          }}
        >
          Charts
        </h3>
      </div>

      <div
        style={{
          display: "grid",
          gap: 14,
          gridTemplateColumns: "1fr",
        }}
      >
        {charts.map((chart, index) => (
          <div
            key={`${chart.title}-${chart.chart_type}-${index}`}
            data-pdf-block="true"
            data-pdf-type="chart"
            style={{
              border: "1px solid #e2e8f0",
              borderRadius: 16,
              padding: 14,
              background: "#ffffff",
              minHeight: 360,
              boxShadow: "0 6px 18px rgba(15, 23, 42, 0.06)",
              width: "100%",
              maxWidth: "100%",
              overflow: "hidden",
              pageBreakInside: "avoid",
              breakInside: "avoid",
            }}
          >
            <div
              style={{
                width: "100%",
                maxWidth: "100%",
                overflow: "hidden",
              }}
            >
              {chart.chart_type === "line" ? <LineChart chart={chart} /> : null}
              {chart.chart_type === "bar" ? <BarChart chart={chart} /> : null}
              {chart.chart_type === "pie" ? <PieChart chart={chart} /> : null}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}