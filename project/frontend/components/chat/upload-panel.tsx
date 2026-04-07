"use client";

type UploadPanelProps = {
  pendingFile: File | null;
  activeDocument: {
    documentId: string;
    filename: string;
    sizeBytes: number;
    status: string;
  } | null;
  isUploading: boolean;
  onSelectFile: (file: File | null) => void;
  onUpload: () => Promise<void>;
  uploadError: string | null;
};

function toFileSizeLabel(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function UploadPanel({
  pendingFile,
  activeDocument,
  isUploading,
  onSelectFile,
  onUpload,
  uploadError,
}: UploadPanelProps) {
  const hasPending = Boolean(pendingFile);

  return (
    <aside className="up-root">
      <div>
        <p className="up-header-label">Session</p>
        <h2 className="up-header-title">Document Session</h2>
        <p className="up-header-sub">
          Upload one document to make your chat context-aware.
        </p>
      </div>

      <div className="up-divider" />

      <label className="up-dropzone">
        <div className="up-dropzone-icon">📂</div>
        <p className="up-dropzone-title">Drop a file or click to browse</p>
        <p className="up-dropzone-sub">PDF · TXT · CSV</p>
        <input
          type="file"
          accept=".pdf,.txt,.csv"
          onChange={(e) => onSelectFile(e.target.files?.[0] ?? null)}
          style={{ display: "none" }}
          disabled={isUploading}
        />
      </label>

      {hasPending && pendingFile && (
        <div className="up-file-card">
          <div className="up-file-row">
            <div className="up-file-icon">📄</div>
            <div>
              <div className="up-file-name">{pendingFile.name}</div>
              <div className="up-file-size">{toFileSizeLabel(pendingFile.size)}</div>
            </div>
          </div>
          <button onClick={onUpload} disabled={isUploading} className="up-btn">
            {isUploading ? "Uploading..." : "Upload Document"}
          </button>
        </div>
      )}

      {uploadError && (
        <div className="up-error">⚠ {uploadError}</div>
      )}

      <div className="up-divider" />

      <div className="up-active">
        <div className="up-active-label">Active Document</div>
        {activeDocument ? (
          <>
            <div className="up-active-name">{activeDocument.filename}</div>
            <div className="up-active-meta">
              <span>{toFileSizeLabel(activeDocument.sizeBytes)}</span>
              <span>ID: {activeDocument.documentId.slice(0, 10)}…</span>
            </div>
            <div>
              <span className="up-active-badge">
                <span className="up-active-dot" />
                {activeDocument.status}
              </span>
            </div>
          </>
        ) : (
          <p className="up-empty-doc">
            No document uploaded yet.<br />
            You can still ask general questions.
          </p>
        )}
      </div>
    </aside>
  );
}