import { useRouter } from "../hooks/useRouter";

export function HelpPage() {
  const { navigate } = useRouter();

  return (
    <div className="page-stack">
      <div className="page-header-row">
        <div>
          <h1 className="page-title">Help &amp; Security Guide</h1>
          <p className="page-subtitle">
            How private document ingestion, grounded RAG citations, and tenant
            privacy work in Enterprise AI Knowledge Assistant.
          </p>
        </div>
      </div>

      <div className="help-grid">
        <section className="surface-panel">
          <h2 className="panel-title">Private Document Access</h2>
          <p className="help-copy">
            Documents uploaded under <strong>My Documents</strong> are strictly
            owned by your user account within your active organization. Even
            organization administrators cannot browse, download, or search
            another employee&apos;s private documents.
          </p>
        </section>

        <section className="surface-panel">
          <h2 className="panel-title">Supported File Formats</h2>
          <p className="help-copy">
            Upload text-based <code>.pdf</code> files (up to 500 pages) and
            UTF-8 <code>.txt</code> files up to 20 MB. Encrypted PDFs and
            scanned image-only PDFs are rejected cleanly because OCR is not
            currently enabled.
          </p>
        </section>

        <section className="surface-panel">
          <h2 className="panel-title">Grounded Answers &amp; Citations</h2>
          <p className="help-copy">
            Every assistant question searches only your{" "}
            <code>completed</code> documents in the active organization using
            384-dimensional <code>pgvector</code> embeddings. Citations (such as{" "}
            <code>S1</code>) map directly to retrieved excerpts and PDF page
            numbers verified by the backend. When evidence is missing or
            insufficient, the assistant abstains rather than guessing.
          </p>
        </section>

        <section className="surface-panel">
          <h2 className="panel-title">Conversations &amp; Organizations</h2>
          <p className="help-copy">
            Conversations are private to their creator and scoped to the active
            organization. Switching organizations in the sidebar isolates both
            visible documents and conversation history.
          </p>
          <div className="help-actions">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => navigate("/documents")}
            >
              Go to My Documents
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => navigate("/chat")}
            >
              Open AI Chat
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}
