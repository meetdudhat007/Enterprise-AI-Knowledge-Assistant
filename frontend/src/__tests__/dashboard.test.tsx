import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { buildMeResponse, installFetchRouter, jsonResponse, TEST_ORG_A } from "../test/mockApi";

describe("Dashboard page", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/");
  });

  it("renders empty states when workspace has no documents or conversations", async () => {
    const me = buildMeResponse("member");
    installFetchRouter((url) => {
      if (url === "/api/auth/me") return jsonResponse(me);
      if (url.startsWith("/api/documents")) {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      if (url.startsWith("/api/conversations")) {
        return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
      }
      return jsonResponse({}, 404);
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /welcome back, alex/i })).toBeInTheDocument();
    });

    expect(await screen.findByText("No documents yet")).toBeInTheDocument();
    expect(await screen.findByText("No conversations yet")).toBeInTheDocument();
    expect(screen.getByText("0 / 0")).toBeInTheDocument();
  });

  it("displays real metrics, recent items, quick actions, and launches question flow", async () => {
    const me = buildMeResponse("member");
    installFetchRouter((url, init) => {
      if (url === "/api/auth/me") return jsonResponse(me);
      if (url.startsWith("/api/documents")) {
        return jsonResponse({
          items: [
            {
              id: "doc-1",
              organization_id: TEST_ORG_A.id,
              owner_id: me.user.id,
              original_filename: "security_handbook.pdf",
              file_extension: "pdf",
              mime_type: "application/pdf",
              file_size_bytes: 2048,
              file_hash: "a".repeat(64),
              processing_status: "completed",
              processing_error_code: null,
              processing_error_message: null,
              page_count: 5,
              chunk_count: 8,
              embedding_model: "sentence-transformers/all-MiniLM-L6-v2",
              created_at: "2026-12-01T11:00:00Z",
              updated_at: "2026-12-01T11:01:00Z",
              processing_started_at: "2026-12-01T11:00:10Z",
              processing_completed_at: "2026-12-01T11:01:00Z",
            },
          ],
          total: 1,
          limit: 50,
          offset: 0,
        });
      }
      if (url.startsWith("/api/conversations") && (!init?.method || init.method === "GET")) {
        return jsonResponse({
          items: [
            {
              id: "conv-1",
              organization_id: TEST_ORG_A.id,
              owner_id: me.user.id,
              title: "Retention Rules",
              created_at: "2026-12-01T11:05:00Z",
              updated_at: "2026-12-01T11:06:00Z",
            },
          ],
          total: 1,
          limit: 20,
          offset: 0,
        });
      }
      if (url === "/api/conversations" && init?.method === "POST") {
        return jsonResponse(
          {
            id: "conv-new",
            organization_id: TEST_ORG_A.id,
            owner_id: me.user.id,
            title: "New conversation",
            created_at: "2026-12-02T10:00:00Z",
            updated_at: "2026-12-02T10:00:00Z",
          },
          201
        );
      }
      if (url === "/api/conversations/conv-new/messages" && init?.method === "POST") {
        return jsonResponse(
          {
            conversation: {
              id: "conv-new",
              organization_id: TEST_ORG_A.id,
              owner_id: me.user.id,
              title: "What encryption applies?",
              created_at: "2026-12-02T10:00:00Z",
              updated_at: "2026-12-02T10:00:02Z",
            },
            user_message: {
              id: "m1",
              conversation_id: "conv-new",
              role: "user",
              content: "What encryption applies?",
              answer_status: null,
              citations: [],
              model_name: null,
              created_at: "2026-12-02T10:00:00Z",
            },
            assistant_message: {
              id: "m2",
              conversation_id: "conv-new",
              role: "assistant",
              content: "AES-256 applies [S1].",
              answer_status: "answered",
              citations: [],
              model_name: "mock",
              created_at: "2026-12-02T10:00:01Z",
            },
            citations: [],
            answer_status: "answered",
            abstained: false,
          },
          201
        );
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("security_handbook.pdf")).toBeInTheDocument();
    });
    expect(screen.getByText("Retention Rules")).toBeInTheDocument();
    expect(screen.getByText("0 / 0")).toBeInTheDocument();

    // Ask question from Dashboard -> opens Chat and executes real API request
    fireEvent.change(
      screen.getByLabelText(/ask a question across your processed documents/i),
      { target: { value: "What encryption applies?" } }
    );
    fireEvent.click(screen.getByRole("button", { name: /ask assistant/i }));

    await waitFor(() => {
      expect(screen.getByText("AES-256 applies [S1].")).toBeInTheDocument();
    });
  });
});
