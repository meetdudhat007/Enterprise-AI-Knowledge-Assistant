import { useCallback, useEffect, useState } from "react";
import { DocumentManager } from "../components/DocumentManager";
import { StatusCard } from "../components/StatusCard";
import { getApiHealth, getDatabaseHealth } from "../services/api";
import type { ConnectionState, SystemStatus } from "../types/health";

function formatConnectionLabel(state: ConnectionState): string {
  switch (state) {
    case "loading":
      return "Checking...";
    case "connected":
      return "Connected";
    case "disconnected":
      return "Disconnected";
  }
}

export function HomePage() {
  const [status, setStatus] = useState<SystemStatus>({
    backend: "loading",
    database: "loading",
    errorMessage: null,
  });

  const checkConnectivity = useCallback(async () => {
    setStatus({
      backend: "loading",
      database: "loading",
      errorMessage: null,
    });

    let backendState: ConnectionState = "disconnected";
    let databaseState: ConnectionState = "disconnected";
    let errorMessage: string | null = null;

    try {
      const apiHealth = await getApiHealth();
      backendState = apiHealth.status === "ok" ? "connected" : "disconnected";
    } catch (error) {
      backendState = "disconnected";
      errorMessage =
        error instanceof Error
          ? error.message
          : "Unable to reach backend service.";
    }

    if (backendState === "connected") {
      try {
        const dbHealth = await getDatabaseHealth();
        databaseState =
          dbHealth.status === "ok" && dbHealth.database === "connected"
            ? "connected"
            : "disconnected";
      } catch (error) {
        databaseState = "disconnected";
        errorMessage =
          error instanceof Error
            ? error.message
            : "Database connectivity check failed.";
      }
    }

    setStatus({
      backend: backendState,
      database: databaseState,
      errorMessage,
    });
  }, []);

  useEffect(() => {
    void checkConnectivity();
  }, [checkConnectivity]);

  return (
    <main className="page-container">
      <section className="card">
        <header className="card-header">
          <p className="eyebrow">Development Environment</p>
          <h1>Enterprise AI Knowledge Assistant</h1>
          <p className="subtitle">
            Phase 4 infrastructure, authentication &amp; document ingestion
          </p>
        </header>

        <div className="status-list">
          <StatusCard label="Frontend" value="Running" state="running" />
          <StatusCard
            label="Backend"
            value={formatConnectionLabel(status.backend)}
            state={status.backend}
          />
          <StatusCard
            label="Database"
            value={formatConnectionLabel(status.database)}
            state={status.database}
          />
          <StatusCard
            label="Environment"
            value={import.meta.env.MODE === "production" ? "Production" : "Development"}
            state="info"
          />
        </div>

        {status.errorMessage && (
          <div className="error-banner" role="alert">
            {status.errorMessage}
          </div>
        )}

        <div className="actions">
          <button
            type="button"
            className="refresh-button"
            onClick={() => void checkConnectivity()}
          >
            Re-check Connectivity
          </button>
        </div>
      </section>

      <DocumentManager />
    </main>
  );
}

