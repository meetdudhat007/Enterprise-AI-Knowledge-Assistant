import type { CitationItem, MessageItem } from "../../types/conversation";
import { formatDateTime } from "../../utils/format";
import { Badge } from "../ui/Badge";
import { Icon } from "../ui/Icon";

interface MessageBubbleProps {
  message: MessageItem;
  selectedCitationId: string | null;
  onInspectCitation: (
    citations: CitationItem[],
    citationId: string
  ) => void;
}

export function MessageBubble({
  message,
  selectedCitationId,
  onInspectCitation,
}: MessageBubbleProps) {
  const isUser = message.role === "user";
  const isAbstained =
    message.answer_status === "insufficient_evidence" ||
    message.answer_status === "no_relevant_documents";

  return (
    <article
      className={`chat-message ${
        isUser ? "chat-message--user" : "chat-message--assistant"
      }`}
      aria-label={isUser ? "Your question" : "Assistant response"}
    >
      <div className="chat-message-header">
        <span className="chat-sender">
          {isUser ? "You" : "Knowledge Assistant"}
        </span>
        <div className="chat-header-badges">
          {!isUser && message.answer_status === "answered" && (
            <Badge tone="success">Grounded answer</Badge>
          )}
          {!isUser && isAbstained && (
            <Badge tone="warning">
              {message.answer_status === "no_relevant_documents"
                ? "No matching evidence"
                : "Insufficient evidence — abstained"}
            </Badge>
          )}
          <span className="chat-timestamp">
            {formatDateTime(message.created_at)}
          </span>
        </div>
      </div>

      <div
        className={`chat-bubble-body ${
          isAbstained ? "chat-bubble-body--abstained" : ""
        }`}
      >
        {isAbstained && (
          <span className="abstain-icon" aria-hidden="true">
            <Icon name="alert" size={16} />
          </span>
        )}
        <p className="chat-message-text">{message.content}</p>
      </div>

      {!isUser && message.citations.length > 0 && (
        <div className="chat-citations-bar" aria-label="Citations">
          <span className="citations-label">Sources:</span>
          {message.citations.map((cite) => {
            const active = selectedCitationId === cite.citation_id;
            return (
              <button
                key={`${cite.citation_id}-${cite.chunk_id}`}
                type="button"
                className={`citation-pill ${
                  active ? "citation-pill--active" : ""
                }`}
                onClick={() =>
                  onInspectCitation(message.citations, cite.citation_id)
                }
              >
                <span className="citation-pill-id">{cite.citation_id}</span>
                <span className="citation-pill-name">{cite.document_name}</span>
                {cite.page_number !== null && (
                  <span className="citation-pill-page">
                    p.{cite.page_number}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}
    </article>
  );
}
