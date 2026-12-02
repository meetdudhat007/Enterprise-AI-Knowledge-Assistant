import { useEffect, useState, type ReactNode } from "react";
import { useAuth } from "../../context/AuthContext";
import { useRouter } from "../../hooks/useRouter";
import { getInitials } from "../../utils/format";
import { Icon, type IconName } from "../ui/Icon";

interface NavItem {
  label: string;
  path: string;
  icon: IconName;
  matchPrefix?: boolean;
}

const PRIMARY_NAV: NavItem[] = [
  { label: "Dashboard", path: "/", icon: "dashboard" },
  { label: "My Documents", path: "/documents", icon: "documents" },
  { label: "Conversations", path: "/chat", icon: "chat", matchPrefix: true },
  { label: "Organization", path: "/organization", icon: "organization" },
];

const SECONDARY_NAV: NavItem[] = [
  { label: "Settings", path: "/settings", icon: "settings" },
  { label: "Help & Support", path: "/help", icon: "help" },
];

interface AppShellProps {
  children: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const {
    user,
    activeOrganization,
    memberships,
    currentMembership,
    logout,
    switchOrganization,
  } = useAuth();
  const { pathname, navigate } = useRouter();

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [headerQuery, setHeaderQuery] = useState("");
  const [switchingOrg, setSwitchingOrg] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [shellError, setShellError] = useState<string | null>(null);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileMenuOpen(false);
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [mobileMenuOpen]);

  const isActiveNav = (item: NavItem) => {
    if (item.matchPrefix) {
      return pathname === item.path || pathname.startsWith(`${item.path}/`);
    }
    return pathname === item.path;
  };

  const handleHeaderSearchSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const cleaned = headerQuery.trim();
    if (!cleaned) return;
    setHeaderQuery("");
    navigate(`/chat?q=${encodeURIComponent(cleaned)}`);
  };

  const handleOrgSwitch = async (event: React.ChangeEvent<HTMLSelectElement>) => {
    const targetOrgId = event.target.value;
    if (!targetOrgId || targetOrgId === activeOrganization?.id) return;
    setSwitchingOrg(true);
    setShellError(null);
    try {
      await switchOrganization(targetOrgId);
      // After switching workspaces, reset conversation detail URL so stale org IDs aren't shown
      if (pathname.startsWith("/chat/")) {
        navigate("/chat");
      }
    } catch (error) {
      setShellError(
        error instanceof Error ? error.message : "Failed to switch organization."
      );
    } finally {
      setSwitchingOrg(false);
    }
  };

  const handleLogout = async () => {
    setLoggingOut(true);
    setShellError(null);
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch (error) {
      setShellError(
        error instanceof Error ? error.message : "Failed to log out."
      );
      setLoggingOut(false);
    }
  };

  const activeMemberships = memberships.filter((m) => m.is_active);
  const roleLabel =
    currentMembership?.role === "organization_admin" ? "Admin" : "Member";

  const sidebarContent = (
    <div className="sidebar-inner">
      <div className="sidebar-brand">
        <div className="brand-mark" aria-hidden="true">
          <Icon name="shield" size={18} />
        </div>
        <div className="brand-copy">
          <span className="brand-title">Knowledge Assistant</span>
          <span className="brand-subtitle">Enterprise Workspace</span>
        </div>
      </div>

      {activeMemberships.length > 0 && (
        <div className="sidebar-workspace">
          <label htmlFor="workspace-switcher" className="workspace-label">
            Active Organization
          </label>
          <select
            id="workspace-switcher"
            className="workspace-select"
            value={activeOrganization?.id ?? ""}
            disabled={switchingOrg || activeMemberships.length < 2}
            onChange={(e) => void handleOrgSwitch(e)}
          >
            {activeMemberships.map((m) => (
              <option key={m.membership_id} value={m.organization_id}>
                {m.organization_name} (
                {m.role === "organization_admin" ? "Admin" : "Member"})
              </option>
            ))}
          </select>
        </div>
      )}

      <nav className="sidebar-nav" aria-label="Primary navigation">
        <div className="nav-section">
          {PRIMARY_NAV.map((item) => {
            const active = isActiveNav(item);
            return (
              <button
                key={item.path}
                type="button"
                className={`nav-link ${active ? "nav-link--active" : ""}`}
                aria-current={active ? "page" : undefined}
                onClick={() => navigate(item.path)}
              >
                <Icon name={item.icon} size={17} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>

        <div className="nav-section nav-section--secondary">
          {SECONDARY_NAV.map((item) => {
            const active = isActiveNav(item);
            return (
              <button
                key={item.path}
                type="button"
                className={`nav-link ${active ? "nav-link--active" : ""}`}
                aria-current={active ? "page" : undefined}
                onClick={() => navigate(item.path)}
              >
                <Icon name={item.icon} size={17} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
      </nav>

      <div className="sidebar-footer">
        <div className="user-summary">
          <div className="user-avatar" aria-hidden="true">
            {getInitials(user?.full_name || user?.email || "User")}
          </div>
          <div className="user-details">
            <span className="user-name">{user?.full_name}</span>
            <span className="user-meta">
              {roleLabel} &middot; {user?.email}
            </span>
          </div>
        </div>
        <button
          type="button"
          className="nav-link nav-link--logout"
          disabled={loggingOut}
          onClick={() => void handleLogout()}
        >
          <Icon name="logout" size={16} />
          <span>{loggingOut ? "Signing out..." : "Sign out"}</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="app-shell">
      <aside className="sidebar-desktop" aria-label="Sidebar">
        {sidebarContent}
      </aside>

      {mobileMenuOpen && (
        <div
          className="sidebar-mobile-backdrop"
          role="presentation"
          onClick={() => setMobileMenuOpen(false)}
        >
          <aside
            className="sidebar-mobile"
            aria-label="Mobile navigation"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="sidebar-mobile-close-row">
              <button
                type="button"
                className="ui-icon-button"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
              >
                <Icon name="close" size={18} />
              </button>
            </div>
            {sidebarContent}
          </aside>
        </div>
      )}

      <div className="app-main-wrapper">
        <header className="top-header">
          <div className="top-header-left">
            <button
              type="button"
              className="mobile-menu-trigger"
              aria-label="Open navigation menu"
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen(true)}
            >
              <Icon name="menu" size={20} />
            </button>
            <form
              className="header-search-form"
              onSubmit={handleHeaderSearchSubmit}
              role="search"
            >
              <Icon name="search" size={16} className="header-search-icon" />
              <input
                type="search"
                className="header-search-input"
                placeholder="Ask your workspace documents a question..."
                aria-label="Ask your workspace documents a question"
                value={headerQuery}
                onChange={(e) => setHeaderQuery(e.target.value)}
              />
            </form>
          </div>
          <div className="top-header-right">
            {activeOrganization && (
              <span className="header-org-pill">
                {activeOrganization.name}
              </span>
            )}
            <button
              type="button"
              className="header-user-button"
              onClick={() => navigate("/settings")}
              aria-label="Account settings"
            >
              <span className="user-avatar user-avatar--sm" aria-hidden="true">
                {getInitials(user?.full_name || user?.email || "User")}
              </span>
              <span className="header-user-name">{user?.full_name}</span>
            </button>
          </div>
        </header>

        {shellError && (
          <div className="shell-alert-bar" role="alert">
            <span>{shellError}</span>
            <button
              type="button"
              className="ui-icon-button"
              aria-label="Dismiss error"
              onClick={() => setShellError(null)}
            >
              <Icon name="close" size={14} />
            </button>
          </div>
        )}

        <main className="app-content">{children}</main>
      </div>
    </div>
  );
}
