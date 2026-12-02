import { useCallback, useEffect, useRef, useState } from "react";
import { CitationDrawer } from "../components/chat/CitationDrawer";
import { MessageBubble } from "../components/chat/MessageBubble";
import { Banner } from "../components/ui/Banner";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { EmptyState } from "../components/ui/EmptyState";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";
import {
  askConversationQuestion,
  createConversation,
  deleteConversation,
  getConversation,
  listConversations,
} from "../services/api";
import type {
  CitationItem,
  ConversationSummary,
  MessageItem,
} from "../types/conversation";
import { formatDateTime } from "../utils/format";

function extractConversationId(pathname: string): string | null {
  if (!pathname.startsWith("/chat/")) return null;
  const raw = pathname.slice("/chat/".length).split("/")[0].trim();
  return raw || null;
}

export function ChatPage() {
  const { activeOrganization } = useAuth();
  const { pathname, search, navigate } = useRouter();

  const routeConversationId = extractConversationId(pathname);

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversation, setActiveConversation] =
    useState<ConversationSummary | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);

  const [loadingList, setLoadingList] = useState(true);
  const [loadingThread, setLoadingThread] = useState(false);
  const [sending, setSending] = useState(false);

  const [question, setQuestion] = useState("");
  const [pendingQuestionText, setPendingQuestionText] = useState<string | null>(
    null
  );
  const [failedQuestion, setFailedQuestion] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [inspectedCitations, setInspectedCitations] = useState<CitationItem[]>(
    []
  );
  const [selectedCitationId, setSelectedCitationId] = useState<string | null>(
    null
  );
  const [mobileSourcesOpen, setMobileSourcesOpen] = useState(false);
  const [mobileThreadsOpen, setMobileThreadsOpen] = useState(false);

  const [deleteTarget, setDeleteTarget] =
    useState<ConversationSummary | null>(null);
  const [deleting, setDeleting] = useState(false);

  const consumedQueryRef = useRef<string | null>(null);
  const skipNextLoadIdRef = useRef<string | null>(null);
  const threadEndRef = useRef<HTMLDivElement | null>(null);

  const loadConversationList = useCallback(async () => {
    if (!activeOrganization) {
      setConversations([]);
      setLoadingList(false);
      return;
    }
    setLoadingList(true);
    try {
      const res = await listConversations(50, 0);
      setConversations(res.items);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Failed to load conversations."
      );
    } finally {
      setLoadingList(false);
    }
  }, [activeOrganization]);

  const loadConversationDetail = useCallback(async (convId: string) => {
    setLoadingThread(true);
    setErrorMessage(null);
    try {
      const detail = await getConversation(convId);
      setActiveConversation(detail.conversation);
      setMessages(detail.messages);

      // Select citations from the most recent assistant message with citations
      const latestWithCitations = [...detail.messages]
        .reverse()
        .find((m) => m.role === "assistant" && m.citations.length > 0);
      if (latestWithCitations) {
        setInspectedCitations(latestWithCitations.citations);
        setSelectedCitationId(latestWithCitations.citations[0].citation_id);
      } else {
        setInspectedCitations([]);
        setSelectedCitationId(null);
      }
    } catch (error) {
      setActiveConversation(null);
      setMessages([]);
      setInspectedCitations([]);
      setSelectedCitationId(null);
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Conversation could not be loaded."
      );
    } finally {
      setLoadingThread(false);
    }
  }, []);

  useEffect(() => {
    void loadConversationList();
  }, [loadConversationList]);

  useEffect(() => {
    if (routeConversationId) {
      if (skipNextLoadIdRef.current === routeConversationId) {
        skipNextLoadIdRef.current = null;
        return;
      }
      void loadConversationDetail(routeConversationId);
    } else {
      setActiveConversation(null);
      setMessages([]);
      setInspectedCitations([]);
      setSelectedCitationId(null);
    }
  }, [routeConversationId, loadConversationDetail]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages, pendingQuestionText]);

  const submitQuestion = useCallback(
    async (rawQuestion: string, targetConversationId?: string | null) => {
      const cleaned = rawQuestion.trim();
      if (!cleaned || sending) return;

      setSending(true);
      setErrorMessage(null);
      setFailedQuestion(null);
      setPendingQuestionText(cleaned);
      setQuestion("");

      try {
        let convId = targetConversationId ?? routeConversationId;
        if (!convId) {
          const created = await createConversation();
          convId = created.id;
          skipNextLoadIdRef.current = convId;
          setActiveConversation(created);
          setConversations((prev) => [created, ...prev]);
          navigate(`/chat/${convId}`, { replace: true });
        }

        const response = await askConversationQuestion(convId, {
          question: cleaned,
        });
        setActiveConversation(response.conversation);
        setMessages((prev) => [
          ...prev.filter(
            (m) =>
              m.id !== response.user_message.id &&
              m.id !== response.assistant_message.id
          ),
          response.user_message,
          response.assistant_message,
        ]);

        setConversations((prev) => {
          const remaining = prev.filter(
            (c) => c.id !== response.conversation.id
          );
          return [response.conversation, ...remaining];
        });

        if (response.citations.length > 0) {
          setInspectedCitations(response.citations);
          setSelectedCitationId(response.citations[0].citation_id);
        } else {
          setInspectedCitations([]);
          setSelectedCitationId(null);
        }
      } catch (error) {
        const msg =
          error instanceof Error
            ? error.message
            : "Unable to get a response from the assistant.";
        setErrorMessage(msg);
        setFailedQuestion(cleaned);
        setQuestion(cleaned);
      } finally {
        setPendingQuestionText(null);
        setSending(false);
      }
    },
    [navigate, routeConversationId, sending]
  );

  // Support deep links like /chat?q=... from the Dashboard or top search bar once
  useEffect(() => {
    const params = new URLSearchParams(search);
    const initialQ = params.get("q")?.trim();
    if (!initialQ) return;
    if (consumedQueryRef.current === initialQ) return;
    consumedQueryRef.current = initialQ;
    navigate("/chat", { replace: true });
    void submitQuestion(initialQ, null);
  }, [search, navigate, submitQuestion]);

  const handleNewConversation = () => {
    if (sending) return;
    setErrorMessage(null);
    setFailedQuestion(null);
    setQuestion("");
    setActiveConversation(null);
    setMessages([]);
    setInspectedCitations([]);
    setSelectedCitationId(null);
    setMobileThreadsOpen(false);
    navigate("/chat");
  };

  const handleFormSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    void submitQuestion(question);
  };

  const handleTextareaKeyDown = (
    event: React.KeyboardEvent<HTMLTextAreaElement>
  ) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submitQuestion(question);
    }
  };

  const handleInspectCitation = (
    citations: CitationItem[],
    citationId: string
  ) => {
    setInspectedCitations(citations);
    setSelectedCitationId(citationId);
    setMobileSourcesOpen(true);
  };

  const handleConfirmDeleteConversation = async () => {
    if (!deleteTarget || deleting) return;
    setDeleting(true);
    setErrorMessage(null);
    try {
      await deleteConversation(deleteTarget.id);
      setConversations((prev) => prev.filter((c) => c.id !== deleteTarget.id));
      if (activeConversation?.id === deleteTarget.id) {
        setActiveConversation(null);
        setMessages([]);
        setInspectedCitations([]);
        setSelectedCitationId(null);
        navigate("/chat", { replace: true });
      }
      setDeleteTarget(null);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Failed to delete conversation."
      );
      setDeleteTarget(null);
    } finally {
      setDeleting(false);
    }
  };

  const threadListContent = (
    <div className="chat-threads-inner">
      <div className="chat-threads-header">
        <h2 className="panel-title">Conversations</h2>
        <button
          type="button"
          className="btn btn-primary btn-xs"
          disabled={sending}
          onClick={handleNewConversation}
        >
          <Icon name="plus" size={14} />
          <span>New</span>
        </button>
      </div>

      {loadingList ? (
        <p className="muted-copy panel-padding-sm">Loading history...</p>
      ) : conversations.length === 0 ? (
        <p className="muted-copy panel-padding-sm">
          No private conversations yet. Ask a question to start one.
        </p>
      ) : (
        <ul className="thread-list">
          {conversations.map((conv) => {
            const active = activeConversation?.id === conv.id;
            return (
              <li
                key={conv.id}
                className={`thread-item ${active ? "thread-item--active" : ""}`}
              >
                <button
                  type="button"
                  className="thread-select-btn"
                  onClick={() => {
                    setMobileThreadsOpen(false);
                    navigate(`/chat/${conv.id}`);
                  }}
                >
                  <span className="thread-title">{conv.title}</span>
                  <span className="thread-date">
                    {formatDateTime(conv.updated_at)}
                  </span>
                </button>
                <button
                  type="button"
                  className="ui-icon-button thread-delete-btn"
                  aria-label={`Delete conversation ${conv.title}`}
                  onClick={() => setDeleteTarget(conv)}
                >
                  <Icon name="trash" size={14} />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );

  return (
    <div className="chat-workspace">
      <aside className="chat-threads-desktop" aria-label="Conversation history">
        {threadListContent}
      </aside>

      {mobileThreadsOpen && (
        <div
          className="ui-drawer-backdrop"
          role="presentation"
          onClick={() => setMobileThreadsOpen(false)}
        >
          <div
            className="chat-threads-drawer"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="drawer-close-row">
              <button
                type="button"
                className="ui-icon-button"
                aria-label="Close conversation list"
                onClick={() => setMobileThreadsOpen(false)}
              >
                <Icon name="close" size={16} />
              </button>
            </div>
            {threadListContent}
          </div>
        </div>
      )}

      <section className="chat-main" aria-label="Active conversation">
        <header className="chat-main-header">
          <div className="chat-main-title-group">
            <button
              type="button"
              className="btn btn-secondary btn-xs mobile-threads-toggle"
              onClick={() => setMobileThreadsOpen(true)}
            >
              <Icon name="chat" size={14} />
              <span>History</span>
            </button>
            <div>
              <h1 className="chat-heading">
                {activeConversation?.title ?? "New Knowledge Assistant Chat"}
              </h1>
              <p className="chat-subheading">
                Grounded exclusively in your authorized documents inside{" "}
                <strong>{activeOrganization?.name}</strong>
              </p>
            </div>
          </div>

          <div className="chat-header-actions">
            {inspectedCitations.length > 0 && (
              <button
                type="button"
                className="btn btn-secondary btn-xs mobile-sources-toggle"
                onClick={() => setMobileSourcesOpen(true)}
              >
                <Icon name="book" size={14} />
                <span>Sources ({inspectedCitations.length})</span>
              </button>
            )}
            {activeConversation && (
              <button
                type="button"
                className="btn btn-danger-outline btn-xs"
                onClick={() => setDeleteTarget(activeConversation)}
              >
                <Icon name="trash" size={14} />
                <span>Delete</span>
              </button>
            )}
          </div>
        </header>

        <div className="chat-messages-scroll">
          {errorMessage && (
            <Banner tone="error" onDismiss={() => setErrorMessage(null)}>
              <div className="error-retry-row">
                <span>{errorMessage}</span>
                {failedQuestion && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    disabled={sending}
                    onClick={() => void submitQuestion(failedQuestion)}
                  >
                    Retry
                  </button>
                )}
              </div>
            </Banner>
          )}

          {loadingThread ? (
            <div className="chat-center-notice">
              <p className="muted-copy">Loading conversation history...</p>
            </div>
          ) : messages.length === 0 && !pendingQuestionText ? (
            <div className="chat-center-notice">
              <EmptyState
                icon="chat"
                title="Ask a grounded question"
                description="Your question is embedded locally, matched against your completed private documents via pgvector, and answered strictly from verified evidence with citations."
              />
            </div>
          ) : (
            <div className="chat-message-list">
              {messages.map((msg) => (
                <MessageBubble
                  key={msg.id}
                  message={msg}
                  selectedCitationId={selectedCitationId}
                  onInspectCitation={handleInspectCitation}
                />
              ))}

              {pendingQuestionText && (
                <>
                  <article className="chat-message chat-message--user">
                    <div className="chat-message-header">
                      <span className="chat-sender">You</span>
                    </div>
                    <div className="chat-bubble-body">
                      <p className="chat-message-text">{pendingQuestionText}</p>
                    </div>
                  </article>
                  <article
                    className="chat-message chat-message--assistant"
                    aria-live="polite"
                  >
                    <div className="chat-message-header">
                      <span className="chat-sender">Knowledge Assistant</span>
                    </div>
                    <div className="chat-bubble-body">
                      <p className="muted-copy">
                        Searching your authorized documents and verifying
                        citations...
                      </p>
                    </div>
                  </article>
                </>
              )}
              <div ref={threadEndRef} />
            </div>
          )}
        </div>

        <form className="chat-composer" onSubmit={handleFormSubmit}>
          <label htmlFor="chat-question-input" className="sr-only">
            Ask a question about your documents
          </label>
          <textarea
            id="chat-question-input"
            className="chat-textarea"
            rows={2}
            placeholder="Ask a question about your uploaded documents... (Enter to send, Shift+Enter for new line)"
            value={question}
            disabled={sending || loadingThread}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={handleTextareaKeyDown}
          />
          <div className="chat-composer-footer">
            <span className="composer-hint">
              Answers cite retrieved sources (`S1`, `S2`) or abstain if evidence
              is insufficient.
            </span>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={sending || loadingThread || !question.trim()}
            >
              <Icon name="send" size={15} />
              <span>{sending ? "Sending..." : "Send"}</span>
            </button>
          </div>
        </form>
      </section>

      <div className="citation-panel-desktop">
        <CitationDrawer
          citations={inspectedCitations}
          selectedCitationId={selectedCitationId}
          onSelectCitation={(id) => setSelectedCitationId(id)}
        />
      </div>

      {mobileSourcesOpen && (
        <div
          className="ui-drawer-backdrop"
          role="presentation"
          onClick={() => setMobileSourcesOpen(false)}
        >
          <div
            className="citation-panel-mobile"
            onClick={(e) => e.stopPropagation()}
          >
            <CitationDrawer
              citations={inspectedCitations}
              selectedCitationId={selectedCitationId}
              onSelectCitation={(id) => setSelectedCitationId(id)}
              onClose={() => setMobileSourcesOpen(false)}
            />
          </div>
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete private conversation"
        description={
          deleteTarget
            ? `Delete "${deleteTarget.title}" and all of its messages? This cannot be undone.`
            : ""
        }
        confirmLabel="Delete conversation"
        busy={deleting}
        onConfirm={() => void handleConfirmDeleteConversation()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
