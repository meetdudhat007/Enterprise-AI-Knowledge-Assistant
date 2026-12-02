import { useCallback, useEffect, useState } from "react";
import { Badge, type BadgeTone } from "../components/ui/Badge";
import { Banner } from "../components/ui/Banner";
import { EmptyState } from "../components/ui/EmptyState";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";
import { listConversations, listDocuments } from "../services/api";
import type { ConversationSummary } from "../types/conversation";
import type { DocumentItem, DocumentProcessingStatus } from "../types/document";
import { formatDateTime, formatFileSize } from "../utils/format";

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

export function DashboardPage() {
  const { user, activeOrganization } = useAuth();
  const { navigate } = useRouter();

  const [question, setQuestion] = useState("");
  const [questionError, setQuestionError] = useState<string | null>(null);

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [totalDocs, setTotalDocs] = useState(0);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [totalConvs, setTotalConvs] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    if (!activeOrganization) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    try {
      const [docsRes, convRes] = await Promise.all([
        listDocuments({ limit: 50, offset: 0 }),
        listConversations(20, 0),
      ]);
      setDocuments(docsRes.items);
      setTotalDocs(docsRes.total);
      setConversations(convRes.items);
      setTotalConvs(convRes.total);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Unable to load workspace overview."
      );
    } finally {
      setLoading(false);
    }
  }, [activeOrganization]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  const handleAskSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const cleaned = question.trim();
    if (!cleaned) {
      setQuestionError("Enter a question to ask your knowledge assistant.");
      return;
    }
    setQuestionError(null);
    navigate(`/chat?q=${encodeURIComponent(cleaned)}`);
  };

  const firstName = user?.full_name.trim().split(/\s+/)[0] || "there";
  const completedCount = documents.filter(
    (d) => d.processing_status === "completed"
  ).length;
  const inProgressCount = documents.filter(
    (d) =>
      d.processing_status === "uploaded" || d.processing_status === "processing"
  ).length;
  const failedCount = documents.filter(
    (d) => d.processing_status === "failed"
  ).length;

  const recentDocs = documents.slice(0, 5);
  const recentConversations = conversations.slice(0, 5);

  return (
    <div className="page-stack">
      <section className="dashboard-welcome" aria-labelledby="welcome-heading">
        <div className="welcome-copy">
          <h1 id="welcome-heading" className="page-title">
            Welcome back, {firstName}
          </h1>
          <p className="page-subtitle">
            Your knowledge assistant is ready to help you find grounded answers
            from your private documents in{" "}
            <strong>{activeOrganization?.name ?? "your workspace"}</strong>.
          </p>
        </div>

        <form
          className="dashboard-ask-card"
          onSubmit={handleAskSubmit}
          aria-label="Ask your knowledge assistant"
        >
          <label htmlFor="dashboard-question" className="form-label">
            Ask a question across your processed documents
          </label>
          <div className="dashboard-ask-row">
            <input
              id="dashboard-question"
              type="text"
              className="form-input dashboard-ask-input"
              placeholder="Example: What data retention or security controls are documented?"
              value={question}
              onChange={(e) => {
                setQuestion(e.target.value);
                if (questionError) setQuestionError(null);
              }}
            />
            <button type="submit" className="btn btn-primary">
              <Icon name="send" size={16} />
              <span>Ask Assistant</span>
            </button>
          </div>
          {questionError && (
            <p className="field-error" role="alert">
              {questionError}
            </p>
          )}
        </form>
      </section>

      {errorMessage && <Banner tone="error">{errorMessage}</Banner>}

      <section aria-label="Quick actions" className="quick-actions-grid">
        <button
          type="button"
          className="quick-action-btn"
          onClick={() => navigate("/documents?upload=1")}
        >
          <span className="quick-action-icon">
            <Icon name="upload" size={18} />
          </span>
          <span className="quick-action-text">
            <strong>Upload Documents</strong>
            <span>Add private PDF or UTF-8 TXT files</span>
          </span>
        </button>

        <button
          type="button"
          className="quick-action-btn"
          onClick={() => navigate("/documents")}
        >
          <span className="quick-action-icon">
            <Icon name="documents" size={18} />
          </span>
          <span className="quick-action-text">
            <strong>Browse Documents</strong>
            <span>Inspect status, chunks, and files</span>
          </span>
        </button>

        <button
          type="button"
          className="quick-action-btn"
          onClick={() => navigate("/chat")}
        >
          <span className="quick-action-icon">
            <Icon name="chat" size={18} />
          </span>
          <span className="quick-action-text">
            <strong>View Conversations</strong>
            <span>Continue private AI Q&amp;A threads</span>
          </span>
        </button>

        <button
          type="button"
          className="quick-action-btn"
          onClick={() => navigate("/organization")}
        >
          <span className="quick-action-icon">
            <Icon name="organization" size={18} />
          </span>
          <span className="quick-action-text">
            <strong>Manage Organization</strong>
            <span>Workspace members &amp; invitations</span>
          </span>
        </button>
      </section>

      <section aria-labelledby="overview-heading" className="overview-section">
        <div className="section-header">
          <h2 id="overview-heading" className="section-title">
            Knowledge Overview
          </h2>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={loading}
            onClick={() => void loadOverview()}
          >
            <Icon name="refresh" size={14} />
            <span>{loading ? "Refreshing..." : "Refresh"}</span>
          </button>
        </div>

        <div className="metrics-grid">
          <div className="metric-panel">
            <span className="metric-label">My Private Documents</span>
            <span className="metric-value">
              {loading ? "—" : totalDocs}
            </span>
            <span className="metric-note">
              Owner-isolated within active organization
            </span>
          </div>

          <div className="metric-panel">
            <span className="metric-label">Indexed &amp; Searchable</span>
            <span className="metric-value">
              {loading ? "—" : completedCount}
            </span>
            <span className="metric-note">
              Completed ingestion with 384-d embeddings
            </span>
          </div>

          <div className="metric-panel">
            <span className="metric-label">Processing / Attention</span>
            <span className="metric-value">
              {loading ? "—" : `${inProgressCount} / ${failedCount}`}
            </span>
            <span className="metric-note">
              Active queue / failed documents
            </span>
          </div>

          <div className="metric-panel">
            <span className="metric-label">Private Conversations</span>
            <span className="metric-value">
              {loading ? "—" : totalConvs}
            </span>
            <span className="metric-note">
              Persisted grounded Q&amp;A sessions
            </span>
          </div>
        </div>
      </section>

      <div className="dashboard-columns">
        <section className="surface-panel" aria-labelledby="recent-docs-heading">
          <div className="panel-header">
            <h2 id="recent-docs-heading" className="panel-title">
              Recent Documents
            </h2>
            <button
              type="button"
              className="text-link"
              onClick={() => navigate("/documents")}
            >
              View all
            </button>
          </div>

          {loading ? (
            <p className="muted-copy">Loading documents...</p>
          ) : recentDocs.length === 0 ? (
            <EmptyState
              icon="documents"
              title="No documents yet"
              description="Upload a PDF or UTF-8 TXT document to index private evidence for AI Q&A."
              action={
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => navigate("/documents?upload=1")}
                >
                  Upload first document
                </button>
              }
            />
          ) : (
            <ul className="compact-list">
              {recentDocs.map((doc) => (
                <li key={doc.id} className="compact-list-item">
                  <button
                    type="button"
                    className="compact-item-link"
                    onClick={() => navigate("/documents")}
                  >
                    <div className="compact-item-main">
                      <span className="compact-item-title">
                        {doc.original_filename}
                      </span>
                      <span className="compact-item-meta">
                        {doc.file_extension.toUpperCase()} &middot;{" "}
                        {formatFileSize(doc.file_size_bytes)} &middot;{" "}
                        {doc.chunk_count} chunks
                      </span>
                    </div>
                    <Badge tone={statusTone(doc.processing_status)}>
                      {doc.processing_status}
                    </Badge>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="surface-panel" aria-labelledby="recent-chats-heading">
          <div className="panel-header">
            <h2 id="recent-chats-heading" className="panel-title">
              Recent Conversations
            </h2>
            <button
              type="button"
              className="text-link"
              onClick={() => navigate("/chat")}
            >
              Open chat
            </button>
          </div>

          {loading ? (
            <p className="muted-copy">Loading conversations...</p>
          ) : recentConversations.length === 0 ? (
            <EmptyState
              icon="chat"
              title="No conversations yet"
              description="Ask a question above or start a new conversation thread to query your documents."
              action={
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => navigate("/chat")}
                >
                  Start a conversation
                </button>
              }
            />
          ) : (
            <ul className="compact-list">
              {recentConversations.map((conv) => (
                <li key={conv.id} className="compact-list-item">
                  <button
                    type="button"
                    className="compact-item-link"
                    onClick={() => navigate(`/chat/${conv.id}`)}
                  >
                    <div className="compact-item-main">
                      <span className="compact-item-title">{conv.title}</span>
                      <span className="compact-item-meta">
                        Updated {formatDateTime(conv.updated_at)}
                      </span>
                    </div>
                    <Icon name="chevronRight" size={16} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
