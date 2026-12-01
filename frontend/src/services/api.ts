import type {
  AuthMeResponse,
  DocumentItem,
  DocumentListResponse,
  DocumentUploadResponse,
} from "../types/document";
import type {
  DatabaseHealthApiResponse,
  HealthApiResponse,
} from "../types/health";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function getCookieValue(name: string): string | null {
  const prefix = `${name}=`;
  const parts = document.cookie.split(";");
  for (const rawPart of parts) {
    const part = rawPart.trim();
    if (part.startsWith(prefix)) {
      return decodeURIComponent(part.slice(prefix.length));
    }
  }
  return null;
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: string };
    if (data?.detail) {
      return data.detail;
    }
  } catch {
    // Ignore non-JSON error bodies
  }
  return `Request failed with status ${response.status}`;
}

async function fetchJson<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrfToken = getCookieValue("eaka_csrf");
    if (csrfToken && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrfToken);
    }
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    method,
    headers,
    credentials: "include",
  });

  if (!response.ok) {
    throw new ApiError(await parseErrorMessage(response), response.status);
  }

  return (await response.json()) as T;
}

export function getApiHealth(): Promise<HealthApiResponse> {
  return fetchJson<HealthApiResponse>("/api/health");
}

export function getDatabaseHealth(): Promise<DatabaseHealthApiResponse> {
  return fetchJson<DatabaseHealthApiResponse>("/api/health/database");
}

export function getCurrentSession(): Promise<AuthMeResponse> {
  return fetchJson<AuthMeResponse>("/api/auth/me");
}

export function listDocuments(): Promise<DocumentListResponse> {
  return fetchJson<DocumentListResponse>("/api/documents?limit=50&offset=0");
}

export function uploadDocument(file: File): Promise<DocumentUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  return fetchJson<DocumentUploadResponse>("/api/documents", {
    method: "POST",
    body: formData,
  });
}

export function retryDocument(documentId: string): Promise<DocumentItem> {
  return fetchJson<DocumentItem>(`/api/documents/${documentId}/retry`, {
    method: "POST",
  });
}

export function deleteDocument(documentId: string): Promise<{ message: string }> {
  return fetchJson<{ message: string }>(`/api/documents/${documentId}`, {
    method: "DELETE",
  });
}

export function getDocumentDownloadUrl(documentId: string): string {
  return `${API_BASE_URL}/api/documents/${documentId}/download`;
}
