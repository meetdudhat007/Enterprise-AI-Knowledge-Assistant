import { useState } from "react";
import { Banner } from "../components/ui/Banner";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";

export function AcceptInvitationPage() {
  const { status, user, acceptInvitation } = useAuth();
  const { search, navigate } = useRouter();

  const initialToken = new URLSearchParams(search).get("token") ?? "";
  const [token, setToken] = useState(initialToken);
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const isSignedIn = status === "authenticated" && user !== null;

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (submitting) return;

    const cleanToken = token.trim();
    if (!cleanToken) {
      setErrorMessage("Invitation token is required.");
      return;
    }

    if (!isSignedIn) {
      if (!fullName.trim()) {
        setErrorMessage("Full name is required to create your account.");
        return;
      }
      if (password.length < 12) {
        setErrorMessage("Password must be at least 12 characters long.");
        return;
      }
    }

    setSubmitting(true);
    setErrorMessage(null);
    try {
      await acceptInvitation(
        isSignedIn
          ? { invitation_token: cleanToken }
          : {
              invitation_token: cleanToken,
              full_name: fullName.trim(),
              password,
            }
      );
      navigate("/", { replace: true });
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Unable to accept invitation token."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-shell">
      <section className="auth-card" aria-labelledby="invite-heading">
        <div className="auth-brand">
          <div className="brand-mark" aria-hidden="true">
            <Icon name="organization" size={20} />
          </div>
          <div>
            <p className="auth-eyebrow">Organization Invitation</p>
            <h1 id="invite-heading" className="auth-title">
              Join an organization workspace
            </h1>
          </div>
        </div>

        <p className="auth-subtitle">
          {isSignedIn
            ? `Signed in as ${user.email}. Paste your invitation token to switch into the invited organization.`
            : "Enter your single-use invitation token to activate your membership."}
        </p>

        {errorMessage && <Banner tone="error">{errorMessage}</Banner>}

        <form className="auth-form" onSubmit={(e) => void handleSubmit(e)} noValidate>
          <div className="form-field">
            <label htmlFor="invite-token" className="form-label">
              Invitation token
            </label>
            <input
              id="invite-token"
              type="text"
              className="form-input"
              placeholder="Paste single-use invitation token"
              value={token}
              disabled={submitting}
              onChange={(e) => setToken(e.target.value)}
              required
            />
          </div>

          {!isSignedIn && (
            <>
              <div className="form-field">
                <label htmlFor="invite-name" className="form-label">
                  Full name
                </label>
                <input
                  id="invite-name"
                  type="text"
                  autoComplete="name"
                  className="form-input"
                  placeholder="Your full name"
                  value={fullName}
                  disabled={submitting}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
              </div>

              <div className="form-field">
                <label htmlFor="invite-password" className="form-label">
                  Set password (new accounts)
                </label>
                <input
                  id="invite-password"
                  type="password"
                  autoComplete="new-password"
                  className="form-input"
                  placeholder="Minimum 12 characters"
                  value={password}
                  disabled={submitting}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
            </>
          )}

          <button
            type="submit"
            className="btn btn-primary btn-full"
            disabled={submitting}
          >
            {submitting ? "Activating membership..." : "Accept invitation"}
          </button>
        </form>

        <div className="auth-footer-links">
          {isSignedIn ? (
            <button
              type="button"
              className="text-link"
              onClick={() => navigate("/")}
            >
              Return to dashboard
            </button>
          ) : (
            <button
              type="button"
              className="text-link"
              onClick={() => navigate("/login")}
            >
              Existing user? Sign in first
            </button>
          )}
        </div>
      </section>
    </main>
  );
}
