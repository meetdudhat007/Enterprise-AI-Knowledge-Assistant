import type {
  DatabaseHealthApiResponse,
  HealthApiResponse,
} from "../types/health";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      Accept: "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(`Request to ${path} failed with status ${response.status}`);
  }

  return (await response.json()) as T;
}

export function getApiHealth(): Promise<HealthApiResponse> {
  return fetchJson<HealthApiResponse>("/api/health");
}

export function getDatabaseHealth(): Promise<DatabaseHealthApiResponse> {
  return fetchJson<DatabaseHealthApiResponse>("/api/health/database");
}

