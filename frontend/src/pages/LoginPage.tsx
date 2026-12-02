import { useEffect, useState } from "react";
import { Banner } from "../components/ui/Banner";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";

export function LoginPage() {
  const { status, sessionExpired, clearSessionExpired, login } = useAuth();
  const { search, navigate } = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const params = new URLSearchParams(search);
  const expiredFlag = params.get("expired") === "1" || sessionExpired;
  const nextPath = params.get("next");

  useEffect(() => {
    if (status === "authenticated") {
      const target =
        nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//")
          ? nextPath
          : "/";
      navigate(target, { replace: true });
    }
  }, [status, nextPath, navigate]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (submitting) return;

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setErrorMessage("Please enter a valid work email address.");
      return;
    }
    if (!password) {
      setErrorMessage("Please enter your password.");
      return;
    }

    setSubmitting(true);
    setErrorMessage(null);
    clearSessionExpired();
    try {
      await login({ email: trimmedEmail, password });
      const target =
        nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//")
          ? nextPath
          : "/";
      navigate(target, { replace: true });
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Unable to sign in."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-shell">
      <section className="auth-card" aria-labelledby="login-heading">
        <div className="auth-brand">
          <div className="brand-mark" aria-hidden="true">
            <Icon name="shield" size={20} />
          </div>
          <div>
            <p className="auth-eyebrow">Enterprise AI Knowledge Assistant</p>
            <h1 id="login-heading" className="auth-title">
              Sign in to your workspace
            </h1>
          </div>
        </div>

        <p className="auth-subtitle">
          Access your private organization documents and grounded AI assistant.
        </p>

        {expiredFlag && (
          <Banner tone="warning">
            Your session expired or was revoked. Please sign in again to continue.
          </Banner>
        )}

        {errorMessage && <Banner tone="error">{errorMessage}</Banner>}

        <form className="auth-form" onSubmit={(e) => void handleSubmit(e)} noValidate>
          <div className="form-field">
            <label htmlFor="login-email" className="form-label">
              Email address
            </label>
            <input
              id="login-email"
              type="email"
              autoComplete="email"
              className="form-input"
              placeholder="name@company.com"
              value={email}
              disabled={submitting}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <div className="form-field">
            <label htmlFor="login-password" className="form-label">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              autoComplete="current-password"
              className="form-input"
              placeholder="Enter your password"
              value={password}
              disabled={submitting}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary btn-full"
            disabled={submitting}
          >
            {submitting ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <div className="auth-footer-links">
          <button
            type="button"
            className="text-link"
            onClick={() => navigate("/register")}
          >
            Create a new organization
          </button>
          <span aria-hidden="true">&middot;</span>
          <button
            type="button"
            className="text-link"
            onClick={() => navigate("/accept-invitation")}
          >
            Have an invitation token?
          </button>
        </div>
      </section>
    </main>
  );
}
