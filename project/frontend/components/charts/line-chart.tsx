import type { ChartSpec } from "../../lib/types";
import {
  CartesianGrid,
  Line,
  LineChart as ReLineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

type LineChartProps = {
  chart: ChartSpec;
};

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

function truncateLabel(value: string, max = 12): string {
  const text = String(value ?? "");
  if (text.length <= max) return text;
  return `${text.slice(0, max)}…`;
}

export function LineChart({ chart }: LineChartProps) {
  const labels = getLabels(chart);
  const values = getSeriesValues(chart);

  const safeLength = Math.min(labels.length, values.length);

  if (!safeLength) {
    return <p style={{ fontSize: 12, color: "#64748b" }}>Line chart unavailable.</p>;
  }

  const data = Array.from({ length: safeLength }, (_, i) => ({
    name: labels[i],
    shortName: truncateLabel(labels[i]),
    value: Number(values[i]) || 0,
  }));

  const manyPoints = data.length > 12;
  const chartHeight = manyPoints ? 360 : 320;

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
          wordBreak: "break-word",
        }}
      >
        {chart.title || "Line Chart"}
      </strong>

      <div
        style={{
          width: "100%",
          height: chartHeight,
          minHeight: chartHeight,
          maxWidth: "100%",
          overflow: "hidden",
        }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <ReLineChart
            data={data}
            margin={{
              top: 10,
              right: 24,   // 🔥 FIX (important)
              left: 12,
              bottom: manyPoints ? 60 : 40,
            }}
          >
            <CartesianGrid strokeDasharray="3 3" />

            <XAxis
              dataKey="shortName"
              interval={0}
              angle={-20}
              textAnchor="end"
              height={manyPoints ? 60 : 40}
              tick={{ fontSize: 11 }}
            />

            <YAxis
              tick={{ fontSize: 11 }}
              width={50}
            />

            <Tooltip
              formatter={(value: number) => [value, "Value"]}
              labelFormatter={(_, payload) => {
                const item = payload?.[0]?.payload;
                return item?.name ?? "";
              }}
            />

            <Line
              type="monotone"
              dataKey="value"
              stroke="#14b8a6"
              strokeWidth={3}
              dot={{ r: 3 }}
              activeDot={{ r: 5 }}
            />
          </ReLineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}