import { getDocumentDownloadUrl } from "../../services/api";
import type { CitationItem } from "../../types/conversation";
import { Badge } from "../ui/Badge";
import { EmptyState } from "../ui/EmptyState";
import { Icon } from "../ui/Icon";

interface CitationDrawerProps {
  citations: CitationItem[];
  selectedCitationId: string | null;
  onSelectCitation: (citationId: string) => void;
  onClose?: () => void;
}

export function CitationDrawer({
  citations,
  selectedCitationId,
  onSelectCitation,
  onClose,
}: CitationDrawerProps) {
  return (
    <aside className="citation-panel" aria-label="Verified sources">
      <div className="citation-panel-header">
        <div>
          <h2 className="panel-title">Verified Sources</h2>
          <p className="citation-panel-subtitle">
            Backend-validated evidence for the selected response
          </p>
        </div>
        {onClose && (
          <button
            type="button"
            className="ui-icon-button mobile-only-close"
            aria-label="Close sources panel"
            onClick={onClose}
          >
            <Icon name="close" size={16} />
          </button>
        )}
      </div>

      {citations.length === 0 ? (
        <div className="panel-padding">
          <EmptyState
            icon="book"
            title="No sources selected"
            description="Select a citation badge on an assistant response to inspect the exact retrieved document, page reference, and excerpt."
          />
        </div>
      ) : (
        <ul className="citation-list">
          {citations.map((cite) => {
            const isSelected = selectedCitationId === cite.citation_id;
            const pageLabel =
              cite.page_number !== null
                ? cite.page_end !== null && cite.page_end !== cite.page_number
                  ? `Pages ${cite.page_number}–${cite.page_end}`
                  : `Page ${cite.page_number}`
                : "Plain text (no page)";

            return (
              <li
                key={`${cite.citation_id}-${cite.chunk_id}`}
                className={`citation-card ${
                  isSelected ? "citation-card--selected" : ""
                }`}
              >
                <button
                  type="button"
                  className="citation-card-header"
                  onClick={() => onSelectCitation(cite.citation_id)}
                >
                  <span className="citation-id-tag">{cite.citation_id}</span>
                  <span className="citation-doc-name">{cite.document_name}</span>
                </button>
                <div className="citation-meta-row">
                  <Badge tone="neutral">{pageLabel}</Badge>
                  <span className="citation-score">
                    Match {(cite.similarity_score * 100).toFixed(0)}%
                  </span>
                </div>
                <blockquote className="citation-excerpt">
                  {cite.excerpt}
                </blockquote>
                <div className="citation-actions">
                  <a
                    className="text-link text-link--sm"
                    href={getDocumentDownloadUrl(cite.document_id)}
                  >
                    <Icon name="download" size={13} />
                    <span>Download source file</span>
                  </a>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </aside>
  );
}
