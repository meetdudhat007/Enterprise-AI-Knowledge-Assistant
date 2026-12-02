import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";

export function UnauthorizedPage() {
  const { status } = useAuth();
  const { navigate } = useRouter();

  return (
    <main className="auth-shell">
      <section className="auth-card" aria-labelledby="unauthorized-heading">
        <div className="auth-brand">
          <div className="brand-mark" aria-hidden="true">
            <Icon name="shield" size={20} />
          </div>
          <div>
            <p className="auth-eyebrow">Access Control</p>
            <h1 id="unauthorized-heading" className="auth-title">
              Access restricted
            </h1>
          </div>
        </div>
        <p className="auth-subtitle">
          You do not have permission to view this page or your active organization
          membership could not be verified.
        </p>
        <div className="auth-actions-row">
          {status === "authenticated" ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => navigate("/")}
            >
              Return to dashboard
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => navigate("/login")}
            >
              Go to sign in
            </button>
          )}
        </div>
      </section>
    </main>
  );
}
