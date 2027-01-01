import React from "react";

export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="card p-8 text-center flex flex-col items-center justify-center">
    <div
      className="w-11 h-11 rounded-full flex items-center justify-center mb-3"
      style={{ backgroundColor: "var(--pink-secondary)", color: "var(--pink-accent)" }}
    >
      {icon}
    </div>
    <h3 className="card-title">{title}</h3>
    <p className="text-[13px] max-w-md mt-1" style={{ color: "var(--text-muted)" }}>
      {description}
    </p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const LoadingBlock: React.FC<{ rows?: number }> = ({ rows = 4 }) => (
  <div className="card p-5 space-y-3 animate-pulse">
    {Array.from({ length: rows }).map((_, i) => (
      <div
        key={i}
        className="h-3.5 rounded-md"
        style={{ width: `${92 - i * 10}%`, backgroundColor: "var(--pink-secondary)" }}
      />
    ))}
  </div>
);

export const ErrorBanner: React.FC<{ message: string; onDismiss?: () => void }> = ({ message, onDismiss }) => (
  <div
    className="rounded-[10px] px-3.5 py-2.5 text-[13px] flex items-center justify-between gap-3"
    style={{
      backgroundColor: "var(--status-risk-bg)",
      color: "var(--status-risk-text)",
      border: "1px solid rgba(171,48,72,0.18)",
    }}
  >
    <span>{message}</span>
    {onDismiss && (
      <button onClick={onDismiss} className="text-[12px] font-medium underline hover:opacity-80">
        Dismiss
      </button>
    )}
  </div>
);

export const ToastNotice: React.FC<{ message: string; onDismiss: () => void }> = ({ message, onDismiss }) => (
  <div
    className="fixed bottom-5 right-5 z-50 rounded-[10px] px-4 py-2.5 text-[13px] font-medium shadow-md flex items-center gap-3 transition-all duration-200"
    style={{
      backgroundColor: "var(--btn-primary-bg)",
      color: "var(--btn-primary-text)",
    }}
    role="status"
  >
    <span>{message}</span>
    <button onClick={onDismiss} className="text-[11px] opacity-75 hover:opacity-100 underline">
      Close
    </button>
  </div>
);

export const ConfirmDialog: React.FC<{
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
}> = ({ open, title, description, confirmLabel = "Confirm", onConfirm, onCancel }) => {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/30"
      onClick={onCancel}
      role="dialog"
      aria-modal="true"
    >
      <div className="card p-5 max-w-sm w-full space-y-3" onClick={(e) => e.stopPropagation()}>
        <h3 className="section-title">{title}</h3>
        <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
          {description}
        </p>
        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onCancel} className="btn-secondary btn-sm">Cancel</button>
          <button onClick={onConfirm} className="btn-primary btn-sm">{confirmLabel}</button>
        </div>
      </div>
    </div>
  );
};
