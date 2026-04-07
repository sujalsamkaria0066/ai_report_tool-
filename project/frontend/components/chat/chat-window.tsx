"use client";

import { useMemo, useState } from "react";

import { queryApi, uploadDocument } from "../../lib/api";
import type { ChatMessage } from "../../lib/types";
import { ChatInput } from "./chat-input";
import { MessageCard } from "./message-card";
import { UploadPanel } from "./upload-panel";

type ActiveDocument = {
  documentId: string;
  filename: string;
  sizeBytes: number;
  status: string;
};

export function ChatWindow() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [activeDocument, setActiveDocument] = useState<ActiveDocument | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [queryError, setQueryError] = useState<string | null>(null);

  const hasMessages = messages.length > 0;

  const headerSubtitle = useMemo(() => {
    if (activeDocument) return `Active: ${activeDocument.filename}`;
    return "Upload a document to start document-aware chat.";
  }, [activeDocument]);

  const latestRenderableMessageId = useMemo(() => {
    for (let index = messages.length - 1; index >= 0; index -= 1) {
      const message = messages[index];
      const response = message.response;
      const hasReport = Boolean(response?.report);
      const hasCharts = Array.isArray(response?.charts) && response.charts.length > 0;
      const hasTables = Array.isArray(response?.tables) && response.tables.length > 0;
      if (message.role === "assistant" && (hasReport || hasCharts || hasTables)) {
        return message.id;
      }
    }
    return null;
  }, [messages]);

  const handleUpload = async () => {
    if (!pendingFile || isUploading) return;
    setIsUploading(true);
    setUploadError(null);
    try {
      const upload = await uploadDocument(pendingFile);
      setActiveDocument({
        documentId: upload.document_id,
        filename: upload.filename,
        sizeBytes: upload.size_bytes,
        status: upload.status,
      });
      setPendingFile(null);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setIsUploading(false);
    }
  };

  const handleSubmit = async () => {
    if (!input.trim() || isLoading) return;
    const trimmedInput = input.trim();
    const userMessage: ChatMessage = {
      id: crypto.randomUUID(),
      role: "user",
      content: trimmedInput,
    };
    setMessages((prev) => [...prev, userMessage]);
    setQueryError(null);
    setIsLoading(true);
    try {
      const response = await queryApi({
        query: trimmedInput,
        document_id: activeDocument?.documentId,
      });
      const assistantMessage: ChatMessage = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: response.content || "",
        response,
      };
      setMessages((prev) => [...prev, assistantMessage]);
      setInput("");
    } catch (err) {
      setQueryError(err instanceof Error ? err.message : "Failed to process request.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <section className="cw-root">
      <UploadPanel
        pendingFile={pendingFile}
        activeDocument={activeDocument}
        isUploading={isUploading}
        onSelectFile={setPendingFile}
        onUpload={handleUpload}
        uploadError={uploadError}
      />

      <div className="cw-panel">
        <header className="cw-header">
          <div className="cw-header-icon">⚡</div>
          <div>
            <h1 className="cw-header-title">AI Report Assistant</h1>
            <p className="cw-header-sub">{headerSubtitle}</p>
          </div>
          <div className="cw-status-dot" />
        </header>

        <div className="cw-messages">
          {!hasMessages ? (
            <div className="cw-empty">
              <div className="cw-empty-icon">📄</div>
              <p className="cw-empty-title">Start a conversation</p>
              <p className="cw-empty-body">
                Upload a document from the left panel, then ask questions to get
                report cards, charts, tables, and sources in your chat.
              </p>
            </div>
          ) : (
            messages.map((message) => (
              <MessageCard
                key={message.id}
                message={message}
                latestRenderableMessageId={latestRenderableMessageId}
              />
            ))
          )}

          {isLoading && (
            <div className="cw-loading">
              <div className="cw-loading-dots">
                <span /><span /><span />
              </div>
              Analyzing your request...
            </div>
          )}

          {queryError && (
            <div className="cw-error">⚠ {queryError}</div>
          )}
        </div>

        <ChatInput
          value={input}
          onChange={setInput}
          onSubmit={handleSubmit}
          isLoading={isLoading}
          hasActiveDocument={Boolean(activeDocument)}
        />
      </div>
    </section>
  );
}