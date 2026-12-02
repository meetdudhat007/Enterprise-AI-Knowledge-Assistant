import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Badge, type BadgeTone } from "../components/ui/Badge";
import { Banner } from "../components/ui/Banner";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { EmptyState } from "../components/ui/EmptyState";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";
import {
  deleteDocument,
  getDocumentDetails,
  getDocumentDownloadUrl,
  getDocumentStatus,
  listDocuments,
  retryDocument,
  uploadDocument,
} from "../services/api";
import type { DocumentItem, DocumentProcessingStatus } from "../types/document";
import { formatDateTime, formatFileSize } from "../utils/format";

const MAX_CLIENT_SIZE_BYTES = 20 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".pdf", ".txt"];

function statusTone(status: DocumentProcessingStatus): BadgeTone {
  switch (status) {
    case "completed":
      return "success";
    case "failed":
      return "error";
    case "processing":
    case "uploaded":
      return "warning";
  }
}

function isAllowedFile(file: File): boolean {
  const lower = file.name.toLowerCase();
  return ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export function DocumentsPage() {
  const { activeOrganization } = useAuth();
  const { search } = useRouter();

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState<
    DocumentProcessingStatus | ""
  >("");
  const [nameFilter, setNameFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const uploadAbortRef = useRef<AbortController | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedDoc, setSelectedDoc] = useState<DocumentItem | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<DocumentItem | null>(null);
  const [busyDocId, setBusyDocId] = useState<string | null>(null);

  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const fetchDocuments = useCallback(async () => {
    if (!activeOrganization) {
      setDocuments([]);
      setTotal(0);
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    try {
      const response = await listDocuments({
        limit: 100,
        offset: 0,
        processingStatus: statusFilter,
      });
      setDocuments(response.items);
      setTotal(response.total);
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to load documents."
      );
    } finally {
      setLoading(false);
    }
  }, [activeOrganization, statusFilter]);

  useEffect(() => {
    void fetchDocuments();
  }, [fetchDocuments]);

  useEffect(() => {
    const params = new URLSearchParams(search);
    if (params.get("upload") === "1") {
      fileInputRef.current?.focus();
    }
  }, [search]);

  const inProgressIds = useMemo(
    () =>
      documents
        .filter(
          (doc) =>
            doc.processing_status === "uploaded" ||
            doc.processing_status === "processing"
        )
        .map((doc) => doc.id),
    [documents]
  );

  // Poll status smoothly while background ingestion runs for uploaded/processing documents
  useEffect(() => {
    if (inProgressIds.length === 0) return;
    let cancelled = false;

    const timer = window.setInterval(async () => {
      try {
        const statuses = await Promise.all(
          inProgressIds.map((id) => getDocumentStatus(id))
        );
        if (cancelled) return;

        let anyTransitioned = false;
        setDocuments((prev) =>
          prev.map((doc) => {
            const updated = statuses.find((s) => s.id === doc.id);
            if (!updated) return doc;
            if (updated.processing_status !== doc.processing_status) {
              anyTransitioned = true;
            }
            return {
              ...doc,
              processing_status: updated.processing_status,
              processing_error_code: updated.processing_error_code,
              processing_error_message: updated.processing_error_message,
              page_count: updated.page_count,
              chunk_count: updated.chunk_count,
              embedding_model: updated.embedding_model,
              processing_started_at: updated.processing_started_at,
              processing_completed_at: updated.processing_completed_at,
            };
          })
        );
        if (anyTransitioned) {
          void fetchDocuments();
        }
      } catch {
        // Ignore transient poll errors; manual refresh stays available
      }
    }, 2000);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [inProgressIds, fetchDocuments]);

  const handleUploadFile = async (file: File) => {
    if (uploading) return;

    setErrorMessage(null);
    setSuccessMessage(null);

    if (!isAllowedFile(file)) {
      setErrorMessage("Only .pdf and UTF-8 .txt files are supported.");
      return;
    }
    if (file.size === 0) {
      setErrorMessage("Selected file is empty.");
      return;
    }
    if (file.size > MAX_CLIENT_SIZE_BYTES) {
      setErrorMessage(
        `File exceeds the ${formatFileSize(MAX_CLIENT_SIZE_BYTES)} maximum upload size.`
      );
      return;
    }

    const controller = new AbortController();
    uploadAbortRef.current = controller;
    setUploading(true);
    setUploadProgress(0);

    try {
      const response = await uploadDocument(
        file,
        (pct) => setUploadProgress(pct),
        controller.signal
      );
      setSuccessMessage(response.message);
      await fetchDocuments();
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Document upload failed."
      );
    } finally {
      uploadAbortRef.current = null;
      setUploading(false);
      setUploadProgress(null);
    }
  };

  const handleCancelUpload = () => {
    uploadAbortRef.current?.abort();
  };

  const handleFileInput = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) {
      void handleUploadFile(file);
    }
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0];
    if (file) {
      void handleUploadFile(file);
    }
  };

  const handleOpenDetails = async (doc: DocumentItem) => {
    setSelectedDoc(doc);
    setLoadingDetail(true);
    setErrorMessage(null);
    try {
      const fresh = await getDocumentDetails(doc.id);
      setSelectedDoc(fresh);
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to load document details."
      );
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleRetry = async (doc: DocumentItem) => {
    if (busyDocId) return;
    setBusyDocId(doc.id);
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      const updated = await retryDocument(doc.id);
      setSuccessMessage(`Requeued "${updated.original_filename}" for processing.`);
      await fetchDocuments();
      if (selectedDoc?.id === doc.id) {
        setSelectedDoc(updated);
      }
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Unable to retry document."
      );
    } finally {
      setBusyDocId(null);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget || busyDocId) return;
    setBusyDocId(deleteTarget.id);
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      const res = await deleteDocument(deleteTarget.id);
      setSuccessMessage(res.message);
      if (selectedDoc?.id === deleteTarget.id) {
        setSelectedDoc(null);
      }
      setDeleteTarget(null);
      await fetchDocuments();
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to delete document."
      );
      setDeleteTarget(null);
    } finally {
      setBusyDocId(null);
    }
  };

  const visibleDocuments = useMemo(() => {
    const q = nameFilter.trim().toLowerCase();
    if (!q) return documents;
    return documents.filter((d) =>
      d.original_filename.toLowerCase().includes(q)
    );
  }, [documents, nameFilter]);

  return (
    <div className="page-stack">
      <div className="page-header-row">
        <div>
          <h1 className="page-title">My Documents</h1>
          <p className="page-subtitle">
            Private PDF and UTF-8 TXT documents owned by you inside{" "}
            <strong>{activeOrganization?.name ?? "your organization"}</strong>.
            Organization administrators cannot inspect your private files.
          </p>
        </div>
        <div className="page-header-actions">
          <button
            type="button"
            className="btn btn-secondary"
            disabled={loading}
            onClick={() => void fetchDocuments()}
          >
            <Icon name="refresh" size={16} />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={uploading}
            onClick={() => fileInputRef.current?.click()}
          >
            <Icon name="upload" size={16} />
            <span>{uploading ? "Uploading..." : "Upload Document"}</span>
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.txt,application/pdf,text/plain"
            aria-label="Choose PDF or TXT file to upload"
            disabled={uploading}
            onChange={handleFileInput}
            hidden
          />
        </div>
      </div>

      <div
        className={`upload-dropzone ${dragActive ? "upload-dropzone--active" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
      >
        <div className="dropzone-main">
          <Icon name="upload" size={20} />
          <div>
            <strong>Drop a PDF or UTF-8 TXT file here</strong>
            <p className="muted-copy">
              Maximum size 20 MB, up to 500 PDF pages. Files are validated and
              chunked for semantic retrieval.
            </p>
          </div>
        </div>
        {uploading && (
          <div className="upload-progress-row">
            <div className="progress-track" aria-label="Upload progress">
              <div
                className="progress-fill"
                style={{ width: `${uploadProgress ?? 10}%` }}
              />
            </div>
            <span className="progress-label">
              {uploadProgress !== null ? `${uploadProgress}%` : "Uploading..."}
            </span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleCancelUpload}
            >
              Cancel
            </button>
          </div>
        )}
      </div>

      {successMessage && (
        <Banner tone="success" onDismiss={() => setSuccessMessage(null)}>
          {successMessage}
        </Banner>
      )}
      {errorMessage && (
        <Banner tone="error" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Banner>
      )}

      <div className="filter-toolbar">
        <div className="filter-group">
          <label htmlFor="doc-search" className="sr-only">
            Filter documents by filename
          </label>
          <input
            id="doc-search"
            type="search"
            className="form-input form-input--compact"
            placeholder="Filter by filename..."
            value={nameFilter}
            onChange={(e) => setNameFilter(e.target.value)}
          />
        </div>

        <div className="filter-group">
          <label htmlFor="doc-status-filter" className="form-label-inline">
            Status:
          </label>
          <select
            id="doc-status-filter"
            className="form-select form-select--compact"
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(
                e.target.value as DocumentProcessingStatus | ""
              )
            }
          >
            <option value="">All ({total})</option>
            <option value="completed">Completed</option>
            <option value="processing">Processing</option>
            <option value="uploaded">Uploaded</option>
            <option value="failed">Failed</option>
          </select>
        </div>
      </div>

      <div className={`documents-workspace ${selectedDoc ? "documents-workspace--split" : ""}`}>
        <section className="surface-panel surface-panel--flush" aria-label="Documents table">
          {loading ? (
            <div className="panel-padding">
              <p className="muted-copy">Loading your private documents...</p>
            </div>
          ) : visibleDocuments.length === 0 ? (
            <div className="panel-padding">
              <EmptyState
                icon="documents"
                title={
                  documents.length === 0
                    ? "No private documents uploaded"
                    : "No matching documents"
                }
                description={
                  documents.length === 0
                    ? "Upload a PDF or TXT document to make its knowledge searchable."
                    : "Adjust your filename or status filter to view documents."
                }
              />
            </div>
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Type</th>
                    <th>Size</th>
                    <th>Indexing</th>
                    <th>Status</th>
                    <th>Uploaded</th>
                    <th className="table-actions-col">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleDocuments.map((doc) => {
                    const isSelected = selectedDoc?.id === doc.id;
                    const isBusy = busyDocId === doc.id;
                    return (
                      <tr
                        key={doc.id}
                        className={isSelected ? "table-row--selected" : ""}
                      >
                        <td>
                          <button
                            type="button"
                            className="table-primary-link"
                            onClick={() => void handleOpenDetails(doc)}
                          >
                            {doc.original_filename}
                          </button>
                          {doc.processing_status === "failed" &&
                            doc.processing_error_message && (
                              <div className="table-error-subtext">
                                {doc.processing_error_message}
                              </div>
                            )}
                        </td>
                        <td>{doc.file_extension.toUpperCase()}</td>
                        <td>{formatFileSize(doc.file_size_bytes)}</td>
                        <td>
                          {doc.chunk_count} chunks
                          {doc.page_count !== null
                            ? ` · ${doc.page_count}p`
                            : ""}
                        </td>
                        <td>
                          <Badge tone={statusTone(doc.processing_status)}>
                            {doc.processing_status}
                          </Badge>
                        </td>
                        <td>{formatDateTime(doc.created_at)}</td>
                        <td className="table-actions-col">
                          <div className="row-actions">
                            <a
                              className="btn btn-secondary btn-xs"
                              href={getDocumentDownloadUrl(doc.id)}
                            >
                              <Icon name="download" size={13} />
                              <span>Download</span>
                            </a>
                            {doc.processing_status === "failed" && (
                              <button
                                type="button"
                                className="btn btn-secondary btn-xs"
                                disabled={isBusy}
                                onClick={() => void handleRetry(doc)}
                              >
                                <Icon name="refresh" size={13} />
                                <span>Retry</span>
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-danger-outline btn-xs"
                              disabled={
                                isBusy || doc.processing_status === "processing"
                              }
                              aria-label={`Delete ${doc.original_filename}`}
                              onClick={() => setDeleteTarget(doc)}
                            >
                              <Icon name="trash" size={13} />
                              <span>Delete</span>
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {selectedDoc && (
          <aside className="surface-panel detail-drawer" aria-label="Document details">
            <div className="panel-header">
              <h2 className="panel-title">Document Details</h2>
              <button
                type="button"
                className="ui-icon-button"
                aria-label="Close document details"
                onClick={() => setSelectedDoc(null)}
              >
                <Icon name="close" size={16} />
              </button>
            </div>

            {loadingDetail && (
              <p className="muted-copy">Refreshing metadata...</p>
            )}

            <dl className="detail-dl">
              <div className="detail-row">
                <dt>Filename</dt>
                <dd>{selectedDoc.original_filename}</dd>
              </div>
              <div className="detail-row">
                <dt>Status</dt>
                <dd>
                  <Badge tone={statusTone(selectedDoc.processing_status)}>
                    {selectedDoc.processing_status}
                  </Badge>
                </dd>
              </div>
              <div className="detail-row">
                <dt>Format</dt>
                <dd>
                  {selectedDoc.file_extension.toUpperCase()} ({selectedDoc.mime_type})
                </dd>
              </div>
              <div className="detail-row">
                <dt>Size</dt>
                <dd>{formatFileSize(selectedDoc.file_size_bytes)}</dd>
              </div>
              <div className="detail-row">
                <dt>Chunks</dt>
                <dd>{selectedDoc.chunk_count}</dd>
              </div>
              <div className="detail-row">
                <dt>Pages</dt>
                <dd>
                  {selectedDoc.page_count !== null
                    ? selectedDoc.page_count
                    : "N/A (plain text)"}
                </dd>
              </div>
              <div className="detail-row">
                <dt>Embedding model</dt>
                <dd>{selectedDoc.embedding_model ?? "Pending"}</dd>
              </div>
              <div className="detail-row">
                <dt>SHA-256 prefix</dt>
                <dd className="mono-text">{selectedDoc.file_hash.slice(0, 16)}...</dd>
              </div>
              <div className="detail-row">
                <dt>Uploaded</dt>
                <dd>{formatDateTime(selectedDoc.created_at)}</dd>
              </div>
              {selectedDoc.processing_completed_at && (
                <div className="detail-row">
                  <dt>Completed</dt>
                  <dd>{formatDateTime(selectedDoc.processing_completed_at)}</dd>
                </div>
              )}
              {selectedDoc.processing_error_message && (
                <div className="detail-row">
                  <dt>Error detail</dt>
                  <dd className="text-error">
                    {selectedDoc.processing_error_message}
                  </dd>
                </div>
              )}
            </dl>
          </aside>
        )}
      </div>

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete private document"
        description={
          deleteTarget
            ? `Permanently delete "${deleteTarget.original_filename}", its indexed chunks, and stored file? This action cannot be undone.`
            : ""
        }
        confirmLabel="Delete document"
        busy={busyDocId !== null}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
