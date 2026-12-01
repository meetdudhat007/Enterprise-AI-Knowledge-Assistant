import type { ConnectionState } from "../types/health";

interface StatusCardProps {
  label: string;
  value: string;
  state: ConnectionState | "running" | "info";
}

const STATE_LABELS: Record<StatusCardProps["state"], string> = {
  loading: "status-badge status-loading",
  connected: "status-badge status-ok",
  running: "status-badge status-ok",
  disconnected: "status-badge status-error",
  info: "status-badge status-info",
};

export function StatusCard({ label, value, state }: StatusCardProps) {
  return (
    <div className="status-row">
      <span className="status-label">{label}</span>
      <span className={STATE_LABELS[state]}>{value}</span>
    </div>
  );
}

