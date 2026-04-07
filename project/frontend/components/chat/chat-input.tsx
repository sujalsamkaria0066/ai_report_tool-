"use client";

type ChatInputProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  isLoading: boolean;
  hasActiveDocument: boolean;
};

export function ChatInput({
  value,
  onChange,
  onSubmit,
  isLoading,
  hasActiveDocument,
}: ChatInputProps) {
  const disabled = isLoading || !value.trim();

  return (
    <div className="ci-root">
      <div className="ci-status-bar">
        <div className={`ci-status-indicator ${hasActiveDocument ? "active" : "inactive"}`} />
        {hasActiveDocument
          ? "Document-aware mode · Ask questions about your uploaded file"
          : "No active document · Upload a file for document-aware answers"}
      </div>

      <div className="ci-input-row">
        <textarea
          className="ci-textarea"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Ask a question about the document..."
          rows={3}
          disabled={isLoading}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              if (!disabled) onSubmit();
            }
          }}
        />
        <button className="ci-send-btn" onClick={onSubmit} disabled={disabled}>
          <span className="ci-send-icon">{isLoading ? "⏳" : "⚡"}</span>
          {isLoading ? "Thinking" : "Send"}
        </button>
      </div>
    </div>
  );
}