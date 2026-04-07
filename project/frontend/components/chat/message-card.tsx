"use client";

import { useMemo, useState } from "react";
import html2canvas from "html2canvas";
import jsPDF from "jspdf";

import { ChartRenderer } from "../charts/chart-renderer";
import { ReportCard } from "../report/report-card";
import { DataTable } from "../tables/data-table";
import { DownloadFileCard } from "./download-file-card";
import { SourceList } from "./source-list";
import type { ChatMessage } from "../../lib/types";

type MessageCardProps = {
  message: ChatMessage;
  latestRenderableMessageId: string | null;
};

export function MessageCard({ message, latestRenderableMessageId }: MessageCardProps) {
  const response = message.response;
  const isAssistant = message.role === "assistant";

  const [isDownloading, setIsDownloading] = useState(false);

  const charts = Array.isArray(response?.charts) ? response.charts : [];
  const tables = Array.isArray(response?.tables) ? response.tables : [];
  const sources = Array.isArray(response?.sources) ? response.sources : [];

  const isDownloadMessage =
    Boolean(response?.download_ready) &&
    !response?.report &&
    charts.length === 0;

  const hasReport = Boolean(response?.report) && !isDownloadMessage;

  const hasRenderableContent =
    hasReport ||
    (!isDownloadMessage && charts.length > 0) ||
    (!isDownloadMessage && tables.length > 0);

  const hasDownload = isAssistant && Boolean(response?.download_ready);

  const assistantLabel = useMemo(() => {
    if (!isAssistant) return "user";
    if (isDownloadMessage) return "assistant • file";
    if (response?.report && charts.length > 0) return "assistant • report + charts";
    if (response?.report) return "assistant • report";
    if (charts.length > 0) return "assistant • charts";
    return "assistant";
  }, [isAssistant, isDownloadMessage, response?.report, charts.length]);

  const buildPdfFileName = () => {
    const rawTitle =
      response?.file_name ||
      response?.report?.title ||
      "business-report";

    const cleaned = String(rawTitle)
      .replace(/\.pdf$/i, "")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/-+/g, "-")
      .replace(/^-|-$/g, "");

    return `${cleaned || "business-report"}.pdf`;
  };

  const renderElementToCanvas = async (element: HTMLElement) => {
    return html2canvas(element, {
      scale: 2,
      useCORS: true,
      backgroundColor: "#ffffff",
      logging: false,
      windowWidth: Math.max(element.scrollWidth, element.clientWidth, 1200),
      windowHeight: Math.max(element.scrollHeight, element.clientHeight, 800),
    });
  };

  const addCanvasAsPagedImage = (
    pdf: jsPDF,
    canvas: HTMLCanvasElement,
    margin: number,
    currentY: number,
  ) => {
    const pageWidth = pdf.internal.pageSize.getWidth();
    const pageHeight = pdf.internal.pageSize.getHeight();
    const usableWidth = pageWidth - margin * 2;
    const usableHeight = pageHeight - margin * 2;

    const imgWidth = usableWidth;
    const imgHeight = (canvas.height * imgWidth) / canvas.width;
    const imgData = canvas.toDataURL("image/png");

    if (imgHeight <= usableHeight - currentY + margin) {
      pdf.addImage(imgData, "PNG", margin, currentY, imgWidth, imgHeight, undefined, "FAST");
      return currentY + imgHeight + 6;
    }

    let heightLeft = imgHeight;
    let position = currentY;

    pdf.addImage(imgData, "PNG", margin, position, imgWidth, imgHeight, undefined, "FAST");
    heightLeft -= usableHeight - (currentY - margin);

    while (heightLeft > 0) {
      pdf.addPage();
      position = margin - (imgHeight - heightLeft);
      pdf.addImage(imgData, "PNG", margin, position, imgWidth, imgHeight, undefined, "FAST");
      heightLeft -= usableHeight;
    }

    const remainder = imgHeight % usableHeight;
    return remainder > 0 ? margin + remainder + 6 : margin + 6;
  };

  const exportReportBlocksToPdf = async (container: HTMLElement, fileName: string) => {
    const pdf = new jsPDF("p", "mm", "a4");
    const margin = 8;
    const pageHeight = pdf.internal.pageSize.getHeight();
    const usableHeight = pageHeight - margin * 2;

    let currentY = margin;

    const blocks = Array.from(
      container.querySelectorAll<HTMLElement>("[data-pdf-block='true']")
    );

    if (blocks.length === 0) {
      const canvas = await renderElementToCanvas(container);
      addCanvasAsPagedImage(pdf, canvas, margin, currentY);
      pdf.save(fileName);
      return;
    }

    for (let index = 0; index < blocks.length; index += 1) {
      const block = blocks[index];
      const canvas = await renderElementToCanvas(block);

      const pageWidth = pdf.internal.pageSize.getWidth();
      const usableWidth = pageWidth - margin * 2;
      const blockHeightMm = (canvas.height * usableWidth) / canvas.width;

      const remainingSpace = pageHeight - margin - currentY;

      const isChartBlock = block.dataset.pdfType === "chart";
      const isTableBlock = block.dataset.pdfType === "table";
      const shouldAvoidSplit = true;

      if (shouldAvoidSplit && blockHeightMm <= usableHeight && blockHeightMm > remainingSpace) {
        pdf.addPage();
        currentY = margin;
      }

      currentY = addCanvasAsPagedImage(pdf, canvas, margin, currentY);

      if (currentY > pageHeight - margin - 10 && index < blocks.length - 1) {
        pdf.addPage();
        currentY = margin;
      }
    }

    pdf.save(fileName);
  };

  const handleDownloadClick = async () => {
    if (isDownloading) return;

    try {
      setIsDownloading(true);

      const targetId = latestRenderableMessageId;
      if (!targetId) {
        console.warn("No renderable report message found for PDF export.");
        return;
      }

      const exportNode = document.getElementById(`report-export-${targetId}`);
      if (!exportNode) {
        console.warn("Rendered report element not found for PDF export.");
        return;
      }

      await exportReportBlocksToPdf(exportNode, buildPdfFileName());
    } catch (error) {
      console.error("PDF export failed:", error);
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <article
      style={{
        alignSelf: isAssistant ? "stretch" : "flex-end",
        maxWidth: isAssistant ? "100%" : "76%",
        background: isAssistant ? "#ffffff" : "#0f172a",
        color: isAssistant ? "#0f172a" : "#ffffff",
        border: isAssistant ? "1px solid #e2e8f0" : "1px solid #0f172a",
        borderRadius: 14,
        padding: 14,
        display: "grid",
        gap: 12,
        boxShadow: isAssistant ? "0 4px 12px rgba(15,23,42,0.06)" : "none",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 12,
        }}
      >
        <strong style={{ textTransform: "capitalize", fontSize: 13 }}>
          {assistantLabel}
        </strong>
      </div>

      {message.content ? (
        <p style={{ margin: 0, whiteSpace: "pre-wrap", lineHeight: 1.5 }}>
          {message.content}
        </p>
      ) : null}

      {hasRenderableContent ? (
        <div
          id={`report-export-${message.id}`}
          style={{
            display: "grid",
            gap: 16,
            background: "#ffffff",
            padding: 4,
            borderRadius: 16,
          }}
        >
          {hasReport ? (
            <div data-pdf-block="true" data-pdf-type="report">
              <ReportCard report={response!.report!} />
            </div>
          ) : null}

          {!isDownloadMessage && charts.length > 0 ? (
            <ChartRenderer charts={charts} />
          ) : null}

          {!isDownloadMessage && tables.length > 0 ? (
            <section
              data-pdf-block="true"
              data-pdf-type="table"
              style={{ display: "grid", gap: 10 }}
            >
              <h4 style={{ margin: 0, fontSize: 13, color: "#334155" }}>
                Tables
              </h4>
              {tables.map((table, index) => (
                <DataTable
                  key={`${table.name}-${index}`}
                  title={table.name || `Table ${index + 1}`}
                  columns={Array.isArray(table.columns) ? table.columns : []}
                  rows={Array.isArray(table.rows) ? table.rows : []}
                />
              ))}
            </section>
          ) : null}
        </div>
      ) : null}

      {hasDownload ? (
        <DownloadFileCard
          fileName={buildPdfFileName()}
          fileUrl={null}
          fileType={response?.file_type || "PDF Document"}
          isDownloading={isDownloading}
          onDownload={handleDownloadClick}
        />
      ) : null}

      <SourceList sources={sources} />
    </article>
  );
}