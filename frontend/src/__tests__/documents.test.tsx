import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { buildMeResponse, installFetchRouter, jsonResponse, TEST_ORG_A } from "../test/mockApi";
import type { DocumentItem } from "../types/document";

describe("Documents page", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/documents");
  });

  it("lists documents, validates unsupported files, retries failed docs, and confirms delete", async () => {
    const me = buildMeResponse("member");
    let docs: DocumentItem[] = [
      {
        id: "doc-failed",
        organization_id: TEST_ORG_A.id,
        owner_id: me.user.id,
        original_filename: "broken.pdf",
        file_extension: "pdf",
        mime_type: "application/pdf",
        file_size_bytes: 1500,
        file_hash: "b".repeat(64),
        processing_status: "failed",
        processing_error_code: "EXTRACTION_ERROR",
        processing_error_message: "Encrypted PDF cannot be processed.",
        page_count: null,
        chunk_count: 0,
        embedding_model: null,
        created_at: "2026-12-01T12:00:00Z",
        updated_at: "2026-12-01T12:01:00Z",
        processing_started_at: null,
        processing_completed_at: null,
      },
    ];

    installFetchRouter((url, init) => {
      if (url === "/api/auth/me") return jsonResponse(me);
      if (url.startsWith("/api/documents?") && (!init?.method || init.method === "GET")) {
        return jsonResponse({ items: docs, total: docs.length, limit: 100, offset: 0 });
      }
      if (url === "/api/documents/doc-failed" && init?.method === "GET") {
        return jsonResponse(docs[0]);
      }
      if (url === "/api/documents/doc-failed/retry" && init?.method === "POST") {
        docs = [
          {
            ...docs[0],
            processing_status: "completed",
            processing_error_code: null,
            processing_error_message: null,
            chunk_count: 3,
            page_count: 1,
          },
        ];
        return jsonResponse(docs[0]);
      }
      if (url === "/api/documents/doc-failed" && init?.method === "DELETE") {
        docs = [];
        return jsonResponse({ message: "Document deleted successfully." });
      }
      if (url === "/api/documents/doc-forbidden" && init?.method === "DELETE") {
        return jsonResponse(
          { detail: "You do not have permission to delete this document." },
          403
        );
      }
      return jsonResponse({ detail: "Not found" }, 404);
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("broken.pdf")).toBeInTheDocument();
    });
    expect(
      screen.getByText("Encrypted PDF cannot be processed.")
    ).toBeInTheDocument();

    // Unsupported extension rejected cleanly before network call
    const fileInput = screen.getByLabelText(/choose pdf or txt file to upload/i);
    const badFile = new File(["binary"], "malware.exe", {
      type: "application/octet-stream",
    });
    fireEvent.change(fileInput, { target: { files: [badFile] } });
    expect(
      await screen.findByText(/only \.pdf and utf-8 \.txt files are supported/i)
    ).toBeInTheDocument();

    // Retry failed document
    fireEvent.click(screen.getByRole("button", { name: /^retry$/i }));
    await waitFor(() => {
      expect(
        screen.getByText(/requeued "broken\.pdf" for processing/i)
      ).toBeInTheDocument();
    });

    // Open document details drawer
    fireEvent.click(screen.getByRole("button", { name: "broken.pdf" }));
    expect(
      await screen.findByRole("heading", { name: /document details/i })
    ).toBeInTheDocument();

    // Delete with confirmation dialog
    fireEvent.click(screen.getByRole("button", { name: /delete broken\.pdf/i }));
    expect(
      await screen.findByRole("dialog")
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /delete document/i }));

    await waitFor(() => {
      expect(screen.getByText("Document deleted successfully.")).toBeInTheDocument();
    });
    expect(screen.getByText("No private documents uploaded")).toBeInTheDocument();
  });
});
