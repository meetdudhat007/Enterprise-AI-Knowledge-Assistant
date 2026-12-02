import { useEffect, useState } from "react";
import { Banner } from "../components/ui/Banner";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";

export function RegisterPage() {
  const { status, register } = useAuth();
  const { navigate } = useRouter();

  const [organizationName, setOrganizationName] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (status === "authenticated") {
      navigate("/", { replace: true });
    }
  }, [status, navigate]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (submitting) return;

    const cleanOrg = organizationName.trim();
    const cleanName = fullName.trim();
    const cleanEmail = email.trim();

    if (!cleanOrg) {
      setErrorMessage("Organization name is required.");
      return;
    }
    if (!cleanName) {
      setErrorMessage("Full name is required.");
      return;
    }
    if (!cleanEmail || !cleanEmail.includes("@")) {
      setErrorMessage("Please enter a valid email address.");
      return;
    }
    if (password.length < 12) {
      setErrorMessage("Password must be at least 12 characters long.");
      return;
    }
    if (password !== confirmPassword) {
      setErrorMessage("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    setErrorMessage(null);
    try {
      await register({
        organization_name: cleanOrg,
        full_name: cleanName,
        email: cleanEmail,
        password,
      });
      navigate("/", { replace: true });
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Registration failed."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-shell">
      <section className="auth-card" aria-labelledby="register-heading">
        <div className="auth-brand">
          <div className="brand-mark" aria-hidden="true">
            <Icon name="shield" size={20} />
          </div>
          <div>
            <p className="auth-eyebrow">Enterprise AI Knowledge Assistant</p>
            <h1 id="register-heading" className="auth-title">
              Create your organization
            </h1>
          </div>
        </div>

        <p className="auth-subtitle">
          Register an isolated workspace and initial administrator account.
        </p>

        {errorMessage && <Banner tone="error">{errorMessage}</Banner>}

        <form className="auth-form" onSubmit={(e) => void handleSubmit(e)} noValidate>
          <div className="form-field">
            <label htmlFor="reg-org" className="form-label">
              Organization name
            </label>
            <input
              id="reg-org"
              type="text"
              className="form-input"
              placeholder="Acme Operations"
              value={organizationName}
              disabled={submitting}
              onChange={(e) => setOrganizationName(e.target.value)}
              required
            />
          </div>

          <div className="form-field">
            <label htmlFor="reg-name" className="form-label">
              Full name
            </label>
            <input
              id="reg-name"
              type="text"
              autoComplete="name"
              className="form-input"
              placeholder="Jordan Patel"
              value={fullName}
              disabled={submitting}
              onChange={(e) => setFullName(e.target.value)}
              required
            />
          </div>

          <div className="form-field">
            <label htmlFor="reg-email" className="form-label">
              Work email
            </label>
            <input
              id="reg-email"
              type="email"
              autoComplete="email"
              className="form-input"
              placeholder="jordan@company.com"
              value={email}
              disabled={submitting}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <div className="form-field">
            <label htmlFor="reg-password" className="form-label">
              Password
            </label>
            <input
              id="reg-password"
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

          <div className="form-field">
            <label htmlFor="reg-confirm" className="form-label">
              Confirm password
            </label>
            <input
              id="reg-confirm"
              type="password"
              autoComplete="new-password"
              className="form-input"
              placeholder="Re-enter your password"
              value={confirmPassword}
              disabled={submitting}
              onChange={(e) => setConfirmPassword(e.target.value)}
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary btn-full"
            disabled={submitting}
          >
            {submitting ? "Creating workspace..." : "Create workspace"}
          </button>
        </form>

        <div className="auth-footer-links">
          <button
            type="button"
            className="text-link"
            onClick={() => navigate("/login")}
          >
            Already have an account? Sign in
          </button>
        </div>
      </section>
    </main>
  );
}
