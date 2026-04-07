export type ChartType = "bar" | "line" | "pie";

export type ChartSeries = {
  name: string;
  data?: number[];
  values?: number[];
};

export type ChartSpec = {
  chart_type: ChartType;
  title: string;
  x_axis?: string[];
  labels: string[];
  series?: ChartSeries[];
  values?: number[];
  meta?: Record<string, unknown>;
};

export type ReportSection = {
  heading?: string;
  title?: string;
  content?: string;
  body?: string;
};

export type ReportSpec = {
  title: string;
  summary: string;
  insights: string[];
  recommendations: string[];
  conclusion: string;
  sections?: Array<ReportSection | string>;
};

export type TableSpec = {
  name: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  row_count?: number;
  numeric_columns?: string[];
  preview?: Array<Record<string, unknown>>;
};

export type QueryRequest = {
  query: string;
  document_id?: string;
};

export type ApiStatus = "success" | "partial" | "failed";

export type ApiResponse = {
  status: ApiStatus;
  content: string;
  report: ReportSpec | null;
  charts: ChartSpec[];
  tables: TableSpec[];
  sources: string[];
  warnings: string[];
  document_id?: string | null;

  download_ready?: boolean;
  download_url?: string | null;
  file_url?: string | null;
  file_name?: string | null;
  file_type?: string | null;
};

export type UploadResponse = {
  document_id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  status: string;
};

export type HealthResponse = {
  status: string;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: ApiResponse;
};

export type DownloadReportRequest = {
  file_name?: string;
};

export type DownloadReportResponse = {
  blob: Blob;
  fileName: string;
};