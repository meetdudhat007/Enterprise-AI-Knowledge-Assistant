import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  deleteDocument,
  getCurrentSession,
  getDocumentDownloadUrl,
  listDocuments,
  retryDocument,
  uploadDocument,
} from "../services/api";
import type { AuthMeResponse, DocumentItem } from "../types/document";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DocumentManager() {
  const [session, setSession] = useState<AuthMeResponse | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [busyDocId, setBusyDocId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    setErrorMessage(null);
    try {
      const me = await getCurrentSession();
      setSession(me);
      setAuthChecked(true);

      if (me.active_organization) {
        setLoadingDocs(true);
        const listResp = await listDocuments();
        setDocuments(listResp.items);
      } else {
        setDocuments([]);
      }
    } catch (error) {
      setAuthChecked(true);
      if (error instanceof ApiError && error.status === 401) {
        setSession(null);
        setDocuments([]);
      } else {
        setErrorMessage(
          error instanceof Error ? error.message : "Failed to load documents."
        );
      }
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const handleFileChange = async (
    event: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setUploading(true);
    setErrorMessage(null);
    setInfoMessage(null);
    try {
      const res = await uploadDocument(file);
      setInfoMessage(res.message);
      await loadWorkspace();
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Document upload failed."
      );
    } finally {
      setUploading(false);
    }
  };

  const handleRetry = async (documentId: string) => {
    setBusyDocId(documentId);
    setErrorMessage(null);
    setInfoMessage(null);
    try {
      await retryDocument(documentId);
      setInfoMessage("Document queued for reprocessing.");
      await loadWorkspace();
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Retry request failed."
      );
    } finally {
      setBusyDocId(null);
    }
  };

  const handleDelete = async (documentId: string) => {
    setBusyDocId(documentId);
    setErrorMessage(null);
    setInfoMessage(null);
    try {
      await deleteDocument(documentId);
      setInfoMessage("Document deleted.");
      await loadWorkspace();
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to delete document."
      );
    } finally {
      setBusyDocId(null);
    }
  };

  return (
    <section className="card doc-card">
      <header className="card-header">
        <p className="eyebrow">Phase 4 Document Ingestion</p>
        <h2>Private Documents</h2>
        <p className="subtitle">
          PDF and UTF-8 TXT ingestion with isolated owner authorization
        </p>
      </header>

      {!authChecked ? (
        <p className="muted-note">Checking session state...</p>
      ) : !session ? (
        <div className="info-banner">
          Sign in via the backend session API (<code>/api/auth/login</code> or{" "}
          <code>/api/auth/register</code>) to upload and manage private
          documents. Full frontend login UI will be added in Phase 6.
        </div>
      ) : !session.active_organization ? (
        <div className="info-banner">
          Signed in as <strong>{session.user.email}</strong>, but no active
          organization membership is selected.
        </div>
      ) : (
        <>
          <div className="doc-toolbar">
            <span className="muted-note">
              Workspace: <strong>{session.active_organization.name}</strong> (
              {session.user.email})
            </span>
            <div className="doc-toolbar-actions">
              <label className="upload-button">
                {uploading ? "Uploading..." : "Upload PDF / TXT"}
                <input
                  type="file"
                  accept=".pdf,.txt,application/pdf,text/plain"
                  disabled={uploading}
                  onChange={(e) => void handleFileChange(e)}
                  hidden
                />
              </label>
              <button
                type="button"
                className="secondary-button"
                disabled={loadingDocs}
                onClick={() => void loadWorkspace()}
              >
                Refresh
              </button>
            </div>
          </div>

          {infoMessage && <div className="info-banner">{infoMessage}</div>}
          {errorMessage && (
            <div className="error-banner" role="alert">
              {errorMessage}
            </div>
          )}

          {loadingDocs ? (
            <p className="muted-note">Loading documents...</p>
          ) : documents.length === 0 ? (
            <p className="empty-state">No private documents uploaded yet.</p>
          ) : (
            <ul className="doc-list">
              {documents.map((doc) => (
                <li key={doc.id} className="doc-item">
                  <div className="doc-item-main">
                    <strong>{doc.original_filename}</strong>
                    <span className="doc-meta">
                      {doc.file_extension.toUpperCase()} &middot;{" "}
                      {formatFileSize(doc.file_size_bytes)} &middot;{" "}
                      {doc.chunk_count} chunks
                      {doc.page_count !== null ? ` · ${doc.page_count} pages` : ""}
                    </span>
                    {doc.processing_status === "failed" &&
                      doc.processing_error_message && (
                        <span className="doc-error-text">
                          {doc.processing_error_message}
                        </span>
                      )}
                  </div>
                  <div className="doc-item-actions">
                    <span
                      className={`status-badge ${
                        doc.processing_status === "completed"
                          ? "status-ok"
                          : doc.processing_status === "failed"
                            ? "status-error"
                            : "status-loading"
                      }`}
                    >
                      {doc.processing_status}
                    </span>
                    <a
                      className="secondary-button link-button"
                      href={getDocumentDownloadUrl(doc.id)}
                    >
                      Download
                    </a>
                    {doc.processing_status === "failed" && (
                      <button
                        type="button"
                        className="secondary-button"
                        disabled={busyDocId === doc.id}
                        onClick={() => void handleRetry(doc.id)}
                      >
                        Retry
                      </button>
                    )}
                    <button
                      type="button"
                      className="danger-button"
                      disabled={
                        busyDocId === doc.id ||
                        doc.processing_status === "processing"
                      }
                      onClick={() => void handleDelete(doc.id)}
                    >
                      Delete
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
