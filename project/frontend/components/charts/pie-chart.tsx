import type { ChartSpec } from "../../lib/types";
import {
  Cell,
  Legend,
  Pie,
  PieChart as RePieChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";

type PieChartProps = {
  chart: ChartSpec;
};

const COLORS = ["#2563eb", "#7c3aed", "#14b8a6", "#f59e0b", "#ef4444", "#06b6d4"];

function getLabels(chart: ChartSpec): string[] {
  if (Array.isArray(chart.labels) && chart.labels.length > 0) {
    return chart.labels.map((item) => String(item));
  }
  if (Array.isArray(chart.x_axis) && chart.x_axis.length > 0) {
    return chart.x_axis.map((item) => String(item));
  }
  return [];
}

function getValues(chart: ChartSpec): number[] {
  const firstSeries = Array.isArray(chart.series) ? chart.series[0] : undefined;

  if (firstSeries?.data?.length) {
    return firstSeries.data.map((v) => Number(v ?? 0));
  }

  if (firstSeries?.values?.length) {
    return firstSeries.values.map((v) => Number(v ?? 0));
  }

  if (Array.isArray(chart.values)) {
    return chart.values.map((v) => Number(v ?? 0));
  }

  return [];
}

export function PieChart({ chart }: PieChartProps) {
  const labels = getLabels(chart);
  const values = getValues(chart);

  const safeLength = Math.min(labels.length, values.length);

  if (!safeLength) {
    return <p style={{ fontSize: 12, color: "#64748b" }}>Pie chart unavailable.</p>;
  }

  const data = Array.from({ length: safeLength }, (_, i) => ({
    name: labels[i],
    value: Number(values[i]) || 0,
  }));

  return (
    <div style={{ display: "grid", gap: 12 }}>
      <strong style={{ fontSize: 14 }}>{chart.title || "Pie Chart"}</strong>

      <div
        style={{
          width: "100%",
          height: 340,
          maxWidth: "100%",
          overflow: "hidden",
        }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <RePieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              outerRadius={100}
              innerRadius={50}
              paddingAngle={2}
              label={false} // 🔥 IMPORTANT (fix overlap)
            >
              {data.map((_, i) => (
                <Cell key={i} fill={COLORS[i % COLORS.length]} />
              ))}
            </Pie>

            <Tooltip />
            <Legend
              verticalAlign="bottom"
              height={36}
              wrapperStyle={{ fontSize: 12 }}
            />
          </RePieChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}