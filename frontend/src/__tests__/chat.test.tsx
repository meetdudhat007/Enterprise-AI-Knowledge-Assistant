import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { buildMeResponse, installFetchRouter, jsonResponse, TEST_ORG_A } from "../test/mockApi";
import type { MessageItem } from "../types/conversation";

describe("AI Chat and citations", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/chat");
  });

  it("renders grounded citations, honest abstention, and handles delete and errors", async () => {
    const me = buildMeResponse("member");
    const convId = "99999999-9999-9999-9999-999999999999";
    let conversations = [
      {
        id: convId,
        organization_id: TEST_ORG_A.id,
        owner_id: me.user.id,
        title: "Security Handbook Q&A",
        created_at: "2026-12-01T12:00:00Z",
        updated_at: "2026-12-01T12:00:00Z",
      },
    ];
    let messages: MessageItem[] = [
      {
        id: "msg-1",
        conversation_id: convId,
        role: "user",
        content: "What encryption is used?",
        answer_status: null,
        citations: [],
        model_name: null,
        created_at: "2026-12-01T12:00:00Z",
      },
      {
        id: "msg-2",
        conversation_id: convId,
        role: "assistant",
        content: "Data at rest requires AES-256 encryption [S1].",
        answer_status: "answered",
        citations: [
          {
            citation_id: "S1",
            document_id: "doc-sec-1",
            document_name: "security-handbook.pdf",
            chunk_id: "chunk-1",
            page_number: 4,
            page_end: 4,
            excerpt: "All stored records must use AES-256 encryption.",
            similarity_score: 0.91,
          },
        ],
        model_name: "gpt-4o-mini",
        created_at: "2026-12-01T12:00:01Z",
      },
    ];

    installFetchRouter((url, init) => {
      if (url === "/api/auth/me") return jsonResponse(me);
      if (url.startsWith("/api/conversations?") && (!init?.method || init.method === "GET")) {
        return jsonResponse({
          items: conversations,
          total: conversations.length,
          limit: 50,
          offset: 0,
        });
      }
      if (url === `/api/conversations/${convId}` && (!init?.method || init.method === "GET")) {
        return jsonResponse({
          conversation: conversations[0],
          messages,
        });
      }
      if (url === `/api/conversations/${convId}/messages` && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { question: string };
        if (body.question.includes("error")) {
          return jsonResponse({ detail: "The AI model request timed out." }, 504);
        }
        const userMsg: MessageItem = {
          id: "msg-3",
          conversation_id: convId,
          role: "user",
          content: body.question,
          answer_status: null,
          citations: [],
          model_name: null,
          created_at: "2026-12-02T10:00:00Z",
        };
        const assistantMsg: MessageItem = {
          id: "msg-4",
          conversation_id: convId,
          role: "assistant",
          content:
            "I couldn't find enough relevant information in your accessible documents to answer that question reliably.",
          answer_status: "no_relevant_documents",
          citations: [],
          model_name: null,
          created_at: "2026-12-02T10:00:01Z",
        };
        messages = [...messages, userMsg, assistantMsg];
        return jsonResponse(
          {
            conversation: conversations[0],
            user_message: userMsg,
            assistant_message: assistantMsg,
            citations: [],
            answer_status: "no_relevant_documents",
            abstained: true,
          },
          201
        );
      }
      if (url === `/api/conversations/${convId}` && init?.method === "DELETE") {
        conversations = [];
        return jsonResponse({ message: "Conversation deleted successfully." });
      }
      return jsonResponse({ detail: "Not found" }, 404);
    });

    window.history.replaceState(null, "", `/chat/${convId}`);
    render(<App />);

    // Renders persisted grounded answer and verified source panel
    await waitFor(() => {
      expect(
        screen.getByText("Data at rest requires AES-256 encryption [S1].")
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Grounded answer")).toBeInTheDocument();
    expect(screen.getAllByText("security-handbook.pdf").length).toBeGreaterThan(0);
    expect(screen.getByText("Page 4")).toBeInTheDocument();
    expect(
      screen.getByText("All stored records must use AES-256 encryption.")
    ).toBeInTheDocument();

    // Provider error keeps typed question and shows retry action
    const textarea = screen.getByLabelText(/ask a question about your documents/i);
    fireEvent.change(textarea, { target: { value: "Trigger timeout error" } });
    fireEvent.click(screen.getByRole("button", { name: /^send$/i }));
    expect(
      await screen.findByText("The AI model request timed out.")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^retry$/i })).toBeInTheDocument();
    expect((textarea as HTMLTextAreaElement).value).toBe("Trigger timeout error");

    // Honest abstention rendering
    fireEvent.change(textarea, {
      target: { value: "What is the office cafeteria menu?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^send$/i }));
    await waitFor(() => {
      expect(screen.getByText("No matching evidence")).toBeInTheDocument();
    });

    // Delete conversation confirmation
    fireEvent.click(screen.getByRole("button", { name: /^delete$/i }));
    fireEvent.click(screen.getByRole("button", { name: /delete conversation$/i }));
    await waitFor(() => {
      expect(window.location.pathname).toBe("/chat");
    });
  });
});
