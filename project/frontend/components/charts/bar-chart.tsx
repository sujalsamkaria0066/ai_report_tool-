import type { ChartSpec } from "../../lib/types";
import {
  Bar,
  BarChart as ReBarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

type BarChartProps = {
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

function getSeriesValues(chart: ChartSpec): number[] {
  const firstSeries = Array.isArray(chart.series) ? chart.series[0] : undefined;

  if (firstSeries) {
    if (Array.isArray(firstSeries.data) && firstSeries.data.length > 0) {
      return firstSeries.data.map((value) => Number(value ?? 0));
    }

    if (Array.isArray(firstSeries.values) && firstSeries.values.length > 0) {
      return firstSeries.values.map((value) => Number(value ?? 0));
    }
  }

  if (Array.isArray(chart.values) && chart.values.length > 0) {
    return chart.values.map((value) => Number(value ?? 0));
  }

  return [];
}

function truncateLabel(value: string, maxLength = 14): string {
  const text = String(value ?? "");
  if (text.length <= maxLength) return text;
  return `${text.slice(0, maxLength)}…`;
}

export function BarChart({ chart }: BarChartProps) {
  const labels = getLabels(chart);
  const points = getSeriesValues(chart);

  if (!labels.length || !points.length) {
    return (
      <p style={{ margin: 0, color: "#64748b", fontSize: 12 }}>
        Bar chart data unavailable.
      </p>
    );
  }

  const safeLength = Math.min(labels.length, points.length);

  if (safeLength === 0) {
    return (
      <p style={{ margin: 0, color: "#64748b", fontSize: 12 }}>
        Bar chart data unavailable.
      </p>
    );
  }

  const data = Array.from({ length: safeLength }, (_, idx) => ({
    name: labels[idx],
    shortName: truncateLabel(labels[idx]),
    value: Number.isFinite(points[idx]) ? Number(points[idx]) : 0,
  }));

  const hasManyBars = data.length > 8;
  const chartHeight = hasManyBars ? 360 : 320;

  return (
    <div
      style={{
        display: "grid",
        gap: 12,
        width: "100%",
        maxWidth: "100%",
        overflow: "hidden",
      }}
    >
      <strong
        style={{
          fontSize: 14,
          color: "#0f172a",
          lineHeight: 1.4,
          wordBreak: "break-word",
        }}
      >
        {chart.title || "Bar Chart"}
      </strong>

      <div
        style={{
          width: "100%",
          maxWidth: "100%",
          height: chartHeight,
          minHeight: chartHeight,
          overflow: "hidden",
        }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <ReBarChart
            data={data}
            margin={{
              top: 10,
              right: 16,
              left: 8,
              bottom: hasManyBars ? 70 : 55,
            }}
          >
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis
              dataKey="shortName"
              angle={-20}
              textAnchor="end"
              interval={0}
              height={hasManyBars ? 70 : 55}
              tick={{ fontSize: 11 }}
            />
            <YAxis tick={{ fontSize: 11 }} width={48} />
            <Tooltip
              formatter={(value: number | string) => [value, "Value"]}
              labelFormatter={(_, payload) => {
                const item = payload?.[0]?.payload;
                return item?.name ?? "";
              }}
            />
            <Bar dataKey="value" radius={[8, 8, 0, 0]} maxBarSize={56}>
              {data.map((_, index) => (
                <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
              ))}
            </Bar>
          </ReBarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}