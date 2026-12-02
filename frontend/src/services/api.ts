import type {
  AcceptInvitationPayload,
  AuthMeResponse,
  ChangePasswordPayload,
  LoginPayload,
  MessageResponse,
  RegisterPayload,
  SwitchOrganizationPayload,
} from "../types/auth";
import type {
  AskQuestionPayload,
  AskQuestionResponse,
  ConversationDetailResponse,
  ConversationListResponse,
  ConversationSummary,
} from "../types/conversation";
import type {
  DocumentItem,
  DocumentListResponse,
  DocumentProcessingStatus,
  DocumentStatusResponse,
  DocumentUploadResponse,
} from "../types/document";
import type {
  DatabaseHealthApiResponse,
  HealthApiResponse,
} from "../types/health";
import type {
  CreateInvitationPayload,
  CreateInvitationResponse,
  InvitationItem,
  InvitationListResponse,
  OrganizationMemberItem,
  PaginatedMembersResponse,
  UpdateMembershipPayload,
} from "../types/organization";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/+$/, "") || "";

export class ApiError extends Error {
  status: number;
  isNetworkError: boolean;

  constructor(message: string, status: number, isNetworkError = false) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.isNetworkError = isNetworkError;
  }
}

type UnauthorizedListener = () => void;
const unauthorizedListeners = new Set<UnauthorizedListener>();

export function subscribeToUnauthorized(
  listener: UnauthorizedListener
): () => void {
  unauthorizedListeners.add(listener);
  return () => {
    unauthorizedListeners.delete(listener);
  };
}

function notifyUnauthorized(): void {
  for (const listener of unauthorizedListeners) {
    listener();
  }
}

export function getCookieValue(name: string): string | null {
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

function parseErrorFromBody(bodyText: string, status: number): string {
  if (bodyText) {
    try {
      const data = JSON.parse(bodyText) as {
        detail?: string | Array<{ msg?: string }>;
      };
      if (typeof data?.detail === "string" && data.detail.trim()) {
        return data.detail;
      }
      if (Array.isArray(data?.detail) && data.detail.length > 0) {
        const firstMsg = data.detail
          .map((item) => item?.msg)
          .filter((msg): msg is string => Boolean(msg))
          .join("; ");
        if (firstMsg) return firstMsg;
      }
    } catch {
      // Ignore non-JSON error payloads
    }
  }
  return `Request failed with status ${status}.`;
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const text = await response.text();
    return parseErrorFromBody(text, response.status);
  } catch {
    return `Request failed with status ${response.status}.`;
  }
}

interface FetchOptions extends RequestInit {
  notifyOn401?: boolean;
}

async function fetchJson<T>(
  path: string,
  options: FetchOptions = {}
): Promise<T> {
  const { notifyOn401 = true, ...init } = options;
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);

  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrfToken = getCookieValue("eaka_csrf");
    if (csrfToken && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrfToken);
    }
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      method,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(
      "Unable to reach the server. Check your connection and try again.",
      0,
      true
    );
  }

  if (!response.ok) {
    const message = await parseErrorMessage(response);
    if (response.status === 401 && notifyOn401) {
      notifyUnauthorized();
    }
    throw new ApiError(message, response.status);
  }

  return (await response.json()) as T;
}

// Health
export function getApiHealth(): Promise<HealthApiResponse> {
  return fetchJson<HealthApiResponse>("/api/health", { notifyOn401: false });
}

export function getDatabaseHealth(): Promise<DatabaseHealthApiResponse> {
  return fetchJson<DatabaseHealthApiResponse>("/api/health/database", {
    notifyOn401: false,
  });
}

// Authentication
export function getCurrentSession(notifyOn401 = false): Promise<AuthMeResponse> {
  return fetchJson<AuthMeResponse>("/api/auth/me", { notifyOn401 });
}

export function loginUser(payload: LoginPayload): Promise<AuthMeResponse> {
  return fetchJson<AuthMeResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
    notifyOn401: false,
  });
}

export function registerOrganizationAdmin(
  payload: RegisterPayload
): Promise<AuthMeResponse> {
  return fetchJson<AuthMeResponse>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
    notifyOn401: false,
  });
}

export function logoutUser(): Promise<MessageResponse> {
  return fetchJson<MessageResponse>("/api/auth/logout", {
    method: "POST",
    notifyOn401: false,
  });
}

export function switchOrganization(
  payload: SwitchOrganizationPayload
): Promise<AuthMeResponse> {
  return fetchJson<AuthMeResponse>("/api/auth/switch-organization", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function changePassword(
  payload: ChangePasswordPayload
): Promise<MessageResponse> {
  return fetchJson<MessageResponse>("/api/auth/change-password", {
    method: "POST",
    body: JSON.stringify(payload),
    notifyOn401: false,
  });
}

export function acceptInvitation(
  payload: AcceptInvitationPayload
): Promise<AuthMeResponse> {
  return fetchJson<AuthMeResponse>("/api/auth/accept-invitation", {
    method: "POST",
    body: JSON.stringify(payload),
    notifyOn401: false,
  });
}

// Organizations, Memberships, Invitations
export function listOrganizationMembers(
  limit = 50,
  offset = 0
): Promise<PaginatedMembersResponse> {
  return fetchJson<PaginatedMembersResponse>(
    `/api/organizations/current/members?limit=${limit}&offset=${offset}`
  );
}

export function updateOrganizationMember(
  membershipId: string,
  payload: UpdateMembershipPayload
): Promise<OrganizationMemberItem> {
  return fetchJson<OrganizationMemberItem>(
    `/api/organizations/current/members/${membershipId}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export function listOrganizationInvitations(
  limit = 50,
  offset = 0
): Promise<InvitationListResponse> {
  return fetchJson<InvitationListResponse>(
    `/api/organizations/current/invitations?limit=${limit}&offset=${offset}`
  );
}

export function createOrganizationInvitation(
  payload: CreateInvitationPayload
): Promise<CreateInvitationResponse> {
  return fetchJson<CreateInvitationResponse>(
    "/api/organizations/current/invitations",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function revokeOrganizationInvitation(
  invitationId: string
): Promise<InvitationItem> {
  return fetchJson<InvitationItem>(
    `/api/organizations/current/invitations/${invitationId}`,
    { method: "DELETE" }
  );
}

// Documents
export function listDocuments(params?: {
  limit?: number;
  offset?: number;
  processingStatus?: DocumentProcessingStatus | "";
}): Promise<DocumentListResponse> {
  const limit = params?.limit ?? 50;
  const offset = params?.offset ?? 0;
  const search = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  if (params?.processingStatus) {
    search.set("processing_status", params.processingStatus);
  }
  return fetchJson<DocumentListResponse>(`/api/documents?${search.toString()}`);
}

export function getDocumentDetails(documentId: string): Promise<DocumentItem> {
  return fetchJson<DocumentItem>(`/api/documents/${documentId}`);
}

export function getDocumentStatus(
  documentId: string
): Promise<DocumentStatusResponse> {
  return fetchJson<DocumentStatusResponse>(
    `/api/documents/${documentId}/status`
  );
}

export function uploadDocument(
  file: File,
  onProgress?: (percent: number) => void,
  signal?: AbortSignal
): Promise<DocumentUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  if (typeof XMLHttpRequest === "undefined") {
    return fetchJson<DocumentUploadResponse>("/api/documents", {
      method: "POST",
      body: formData,
      signal,
    });
  }

  return new Promise<DocumentUploadResponse>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}/api/documents`);
    xhr.withCredentials = true;
    xhr.setRequestHeader("Accept", "application/json");

    const csrfToken = getCookieValue("eaka_csrf");
    if (csrfToken) {
      xhr.setRequestHeader("X-CSRF-Token", csrfToken);
    }

    const handleAbortSignal = () => {
      xhr.abort();
    };
    if (signal) {
      if (signal.aborted) {
        reject(new ApiError("Upload cancelled.", 0));
        return;
      }
      signal.addEventListener("abort", handleAbortSignal, { once: true });
    }

    xhr.upload.onprogress = (event) => {
      if (onProgress && event.lengthComputable && event.total > 0) {
        const pct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        onProgress(pct);
      }
    };

    xhr.onload = () => {
      signal?.removeEventListener("abort", handleAbortSignal);
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as DocumentUploadResponse);
        } catch {
          reject(new ApiError("Invalid upload response from server.", xhr.status));
        }
        return;
      }
      if (xhr.status === 401) {
        notifyUnauthorized();
      }
      reject(new ApiError(parseErrorFromBody(xhr.responseText, xhr.status), xhr.status));
    };

    xhr.onerror = () => {
      signal?.removeEventListener("abort", handleAbortSignal);
      reject(
        new ApiError(
          "Upload failed due to a network interruption. Please try again.",
          0,
          true
        )
      );
    };

    xhr.onabort = () => {
      signal?.removeEventListener("abort", handleAbortSignal);
      reject(new ApiError("Upload was cancelled.", 0));
    };

    xhr.send(formData);
  });
}

export function retryDocument(documentId: string): Promise<DocumentItem> {
  return fetchJson<DocumentItem>(`/api/documents/${documentId}/retry`, {
    method: "POST",
  });
}

export function deleteDocument(documentId: string): Promise<MessageResponse> {
  return fetchJson<MessageResponse>(`/api/documents/${documentId}`, {
    method: "DELETE",
  });
}

export function getDocumentDownloadUrl(documentId: string): string {
  return `${API_BASE_URL}/api/documents/${documentId}/download`;
}

// Conversations & RAG Q&A
export function listConversations(
  limit = 50,
  offset = 0
): Promise<ConversationListResponse> {
  return fetchJson<ConversationListResponse>(
    `/api/conversations?limit=${limit}&offset=${offset}`
  );
}

export function createConversation(
  title?: string
): Promise<ConversationSummary> {
  return fetchJson<ConversationSummary>("/api/conversations", {
    method: "POST",
    body: JSON.stringify(title ? { title } : {}),
  });
}

export function getConversation(
  conversationId: string
): Promise<ConversationDetailResponse> {
  return fetchJson<ConversationDetailResponse>(
    `/api/conversations/${conversationId}`
  );
}

export function deleteConversation(
  conversationId: string
): Promise<MessageResponse> {
  return fetchJson<MessageResponse>(`/api/conversations/${conversationId}`, {
    method: "DELETE",
  });
}

export function askConversationQuestion(
  conversationId: string,
  payload: AskQuestionPayload
): Promise<AskQuestionResponse> {
  return fetchJson<AskQuestionResponse>(
    `/api/conversations/${conversationId}/messages`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}
