import { useCallback, useEffect, useState } from "react";
import { Badge } from "../components/ui/Badge";
import { Banner } from "../components/ui/Banner";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";
import { getApiHealth, getDatabaseHealth } from "../services/api";
import type { ConnectionState } from "../types/health";
import { formatDateTime } from "../utils/format";

export function SettingsPage() {
  const {
    user,
    activeOrganization,
    currentMembership,
    logout,
    changePassword,
  } = useAuth();
  const { navigate } = useRouter();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [savingPassword, setSavingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [passwordSuccess, setPasswordSuccess] = useState<string | null>(null);

  const [backendState, setBackendState] = useState<ConnectionState>("loading");
  const [dbState, setDbState] = useState<ConnectionState>("loading");
  const [loggingOut, setLoggingOut] = useState(false);

  const checkHealth = useCallback(async () => {
    setBackendState("loading");
    setDbState("loading");
    try {
      const api = await getApiHealth();
      const ok = api.status === "ok";
      setBackendState(ok ? "connected" : "disconnected");
      if (ok) {
        const db = await getDatabaseHealth();
        setDbState(
          db.status === "ok" && db.database === "connected"
            ? "connected"
            : "disconnected"
        );
      } else {
        setDbState("disconnected");
      }
    } catch {
      setBackendState("disconnected");
      setDbState("disconnected");
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  const handlePasswordSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (savingPassword) return;
    setPasswordError(null);
    setPasswordSuccess(null);

    if (!currentPassword) {
      setPasswordError("Current password is required.");
      return;
    }
    if (newPassword.length < 12) {
      setPasswordError("New password must be at least 12 characters long.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordError("New passwords do not match.");
      return;
    }

    setSavingPassword(true);
    try {
      const message = await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setPasswordSuccess(message);
      navigate("/login", { replace: true });
    } catch (error) {
      setPasswordError(
        error instanceof Error ? error.message : "Password update failed."
      );
    } finally {
      setSavingPassword(false);
    }
  };

  const handleSignOut = async () => {
    setLoggingOut(true);
    try {
      await logout();
      navigate("/login", { replace: true });
    } finally {
      setLoggingOut(false);
    }
  };

  return (
    <div className="page-stack">
      <div className="page-header-row">
        <div>
          <h1 className="page-title">Settings &amp; Profile</h1>
          <p className="page-subtitle">
            Account details, active organization membership, password security,
            and system connectivity.
          </p>
        </div>
      </div>

      <div className="settings-grid">
        <section className="surface-panel" aria-labelledby="profile-heading">
          <h2 id="profile-heading" className="panel-title">
            Account Information
          </h2>
          <dl className="detail-dl">
            <div className="detail-row">
              <dt>Full name</dt>
              <dd>{user?.full_name}</dd>
            </div>
            <div className="detail-row">
              <dt>Email address</dt>
              <dd>{user?.email}</dd>
            </div>
            <div className="detail-row">
              <dt>Account status</dt>
              <dd>
                <Badge tone={user?.is_active ? "success" : "error"}>
                  {user?.is_active ? "Active" : "Inactive"}
                </Badge>
              </dd>
            </div>
            <div className="detail-row">
              <dt>Active organization</dt>
              <dd>{activeOrganization?.name ?? "None selected"}</dd>
            </div>
            <div className="detail-row">
              <dt>Workspace role</dt>
              <dd>
                {currentMembership?.role === "organization_admin"
                  ? "Organization Admin"
                  : "Member"}
              </dd>
            </div>
            {user?.created_at && (
              <div className="detail-row">
                <dt>Member since</dt>
                <dd>{formatDateTime(user.created_at)}</dd>
              </div>
            )}
          </dl>

          <div className="settings-session-actions">
            <button
              type="button"
              className="btn btn-secondary"
              disabled={loggingOut}
              onClick={() => void handleSignOut()}
            >
              <Icon name="logout" size={16} />
              <span>{loggingOut ? "Signing out..." : "Sign out of session"}</span>
            </button>
          </div>
        </section>

        <section className="surface-panel" aria-labelledby="password-heading">
          <h2 id="password-heading" className="panel-title">
            Change Password
          </h2>
          <p className="muted-copy">
            Updating your password revokes all active browser sessions and
            requires signing in again.
          </p>

          {passwordSuccess && <Banner tone="success">{passwordSuccess}</Banner>}
          {passwordError && <Banner tone="error">{passwordError}</Banner>}

          <form
            className="auth-form"
            onSubmit={(e) => void handlePasswordSubmit(e)}
            noValidate
          >
            <div className="form-field">
              <label htmlFor="settings-current-pw" className="form-label">
                Current password
              </label>
              <input
                id="settings-current-pw"
                type="password"
                autoComplete="current-password"
                className="form-input"
                value={currentPassword}
                disabled={savingPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="settings-new-pw" className="form-label">
                New password (min 12 characters)
              </label>
              <input
                id="settings-new-pw"
                type="password"
                autoComplete="new-password"
                className="form-input"
                value={newPassword}
                disabled={savingPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="settings-confirm-pw" className="form-label">
                Confirm new password
              </label>
              <input
                id="settings-confirm-pw"
                type="password"
                autoComplete="new-password"
                className="form-input"
                value={confirmPassword}
                disabled={savingPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={savingPassword}
            >
              {savingPassword ? "Updating..." : "Update password"}
            </button>
          </form>
        </section>
      </div>

      <section className="surface-panel" aria-labelledby="system-health-heading">
        <div className="panel-header">
          <h2 id="system-health-heading" className="panel-title">
            Service Connectivity
          </h2>
          <button
            type="button"
            className="btn btn-secondary btn-xs"
            onClick={() => void checkHealth()}
          >
            <Icon name="refresh" size={14} />
            <span>Re-check</span>
          </button>
        </div>
        <div className="health-status-row">
          <div className="health-pill">
            <span>Backend API</span>
            <Badge
              tone={
                backendState === "connected"
                  ? "success"
                  : backendState === "loading"
                    ? "warning"
                    : "error"
              }
            >
              {backendState}
            </Badge>
          </div>
          <div className="health-pill">
            <span>PostgreSQL + pgvector</span>
            <Badge
              tone={
                dbState === "connected"
                  ? "success"
                  : dbState === "loading"
                    ? "warning"
                    : "error"
              }
            >
              {dbState}
            </Badge>
          </div>
        </div>
      </section>
    </div>
  );
}
