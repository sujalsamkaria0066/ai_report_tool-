"use client";

import { Download, FileText } from "lucide-react";

type DownloadFileCardProps = {
  fileName?: string | null;
  fileUrl?: string | null;
  fileType?: string | null;
  isDownloading?: boolean;
  onDownload?: () => Promise<void> | void;
};

export function DownloadFileCard({
  fileName,
  fileUrl,
  fileType,
  isDownloading = false,
  onDownload,
}: DownloadFileCardProps) {
  const label = fileName?.trim() || "report.pdf";
  const meta = fileType?.trim() || "PDF Document";
  const canDownload = Boolean(onDownload || fileUrl);

  const handleClick = async () => {
    if (isDownloading || !canDownload) return;

    if (onDownload) {
      await onDownload();
      return;
    }

    if (fileUrl) {
      window.open(fileUrl, "_blank", "noopener,noreferrer");
    }
  };

  return (
    <button
      type="button"
      onClick={handleClick}
      disabled={isDownloading || !canDownload}
      style={{
        width: "100%",
        border: "1px solid #dbeafe",
        background: "#ffffff",
        borderRadius: 16,
        padding: 12,
        display: "flex",
        alignItems: "center",
        gap: 12,
        cursor: isDownloading || !canDownload ? "not-allowed" : "pointer",
        textAlign: "left",
        boxShadow: "0 8px 24px rgba(15,23,42,0.06)",
        opacity: isDownloading ? 0.75 : 1,
        transition: "all 0.2s ease",
      }}
      aria-label={`Download ${label}`}
      title={label}
    >
      <div
        style={{
          width: 48,
          height: 48,
          minWidth: 48,
          borderRadius: 14,
          display: "grid",
          placeItems: "center",
          background: "#eff6ff",
          border: "1px solid #bfdbfe",
          color: "#1d4ed8",
        }}
      >
        <FileText size={22} />
      </div>

      <div style={{ flex: 1, minWidth: 0, display: "grid", gap: 4 }}>
        <div
          style={{
            fontSize: 11,
            fontWeight: 700,
            color: "#2563eb",
            textTransform: "uppercase",
            letterSpacing: 0.5,
          }}
        >
          PDF
        </div>

        <div
          style={{
            fontSize: 14,
            fontWeight: 600,
            color: "#0f172a",
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
            lineHeight: 1.3,
          }}
        >
          {label}
        </div>

        <div
          style={{
            fontSize: 12,
            color: "#64748b",
            lineHeight: 1.4,
          }}
        >
          {isDownloading
            ? "Preparing PDF..."
            : canDownload
              ? meta
              : "File not available"}
        </div>
      </div>

      <div
        style={{
          width: 36,
          height: 36,
          minWidth: 36,
          borderRadius: 10,
          display: "grid",
          placeItems: "center",
          background: "#f8fafc",
          border: "1px solid #e2e8f0",
          color: canDownload ? "#1d4ed8" : "#94a3b8",
        }}
      >
        <Download size={18} />
      </div>
    </button>
  );
}