declare const process: { env?: Record<string, string | undefined> } | undefined;

import type {
  ApiResponse,
  DownloadReportRequest,
  DownloadReportResponse,
  HealthResponse,
  QueryRequest,
  UploadResponse,
} from "./types";

function resolveApiBaseUrl(): string {
  const envBase = process?.env?.NEXT_PUBLIC_API_BASE_URL;
  if (envBase) {
    return envBase.replace(/\/$/, "");
  }

  if (typeof window !== "undefined") {
    const { protocol, hostname } = window.location;
    return `${protocol}//${hostname}:8000`;
  }

  return "http://localhost:8000";
}

export const API_BASE_URL = resolveApiBaseUrl();

function normalizeApiResponse(payload: unknown): ApiResponse {
  const raw = (payload ?? {}) as Partial<ApiResponse>;

  return {
    status:
      raw.status === "success" || raw.status === "partial" || raw.status === "failed"
        ? raw.status
        : "success",

    content: typeof raw.content === "string" ? raw.content : "",

    report: raw.report ?? null,
    charts: Array.isArray(raw.charts) ? raw.charts : [],
    tables: Array.isArray(raw.tables) ? raw.tables : [],
    sources: Array.isArray(raw.sources) ? raw.sources.map((item) => String(item)) : [],
    warnings: Array.isArray(raw.warnings) ? raw.warnings.map((item) => String(item)) : [],

    document_id: typeof raw.document_id === "string" ? raw.document_id : null,

    download_ready: Boolean(raw.download_ready),
    download_url: typeof raw.download_url === "string" ? raw.download_url : null,
    file_url: typeof raw.file_url === "string" ? raw.file_url : null,
    file_name: typeof raw.file_name === "string" ? raw.file_name : null,
    file_type: typeof raw.file_type === "string" ? raw.file_type : null,
  };
}

async function parseErrorResponse(response: Response): Promise<string> {
  const contentType = response.headers.get("content-type") ?? "";

  if (contentType.includes("application/json")) {
    try {
      const data = (await response.json()) as { detail?: unknown };
      if (typeof data.detail === "string") {
        return data.detail;
      }
      return JSON.stringify(data.detail ?? data);
    } catch {
      return await response.text();
    }
  }

  return await response.text();
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    const detail = await parseErrorResponse(response);
    throw new Error(`API ${response.status}: ${detail || response.statusText}`);
  }

  return (await response.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/health", {
    method: "GET",
  });
}

export async function queryApi(payload: QueryRequest): Promise<ApiResponse> {
  const response = await request<ApiResponse>("/query", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  return normalizeApiResponse(response);
}

export async function uploadDocument(file: File): Promise<UploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return request<UploadResponse>("/upload", {
    method: "POST",
    body: formData,
  });
}

/**
 * Optional backend fallback download.
 * Current primary flow is frontend-rendered PDF export from MessageCard.
 * Keep this only if you want a server-generated backup.
 */
export async function downloadReportApi(
  payload: DownloadReportRequest = {},
): Promise<DownloadReportResponse> {
  const response = await fetch(`${API_BASE_URL}/download-report`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      file_name: payload.file_name ?? null,
    }),
  });

  if (!response.ok) {
    const detail = await parseErrorResponse(response);
    throw new Error(`API ${response.status}: ${detail || response.statusText}`);
  }

  const blob = await response.blob();

  const disposition = response.headers.get("content-disposition") ?? "";
  const match =
    disposition.match(/filename\*?=(?:UTF-8'')?"?([^"]+)"?/i) ||
    disposition.match(/filename="?([^"]+)"?/i);

  const decodedHeaderName = match?.[1] ? decodeURIComponent(match[1]) : null;
  const fileName = decodedHeaderName || payload.file_name || "report.pdf";

  return {
    blob,
    fileName,
  };
}