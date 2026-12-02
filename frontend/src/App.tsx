import { useEffect } from "react";
import { AppShell } from "./components/layout/AppShell";
import { Icon } from "./components/ui/Icon";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { RouterProvider, useRouter } from "./hooks/useRouter";
import { AcceptInvitationPage } from "./pages/AcceptInvitationPage";
import { ChatPage } from "./pages/ChatPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { HelpPage } from "./pages/HelpPage";
import { LoginPage } from "./pages/LoginPage";
import { OrganizationPage } from "./pages/OrganizationPage";
import { RegisterPage } from "./pages/RegisterPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UnauthorizedPage } from "./pages/UnauthorizedPage";

function LoadingScreen() {
  return (
    <main className="auth-shell" aria-busy="true" aria-live="polite">
      <div className="loading-card">
        <div className="brand-mark" aria-hidden="true">
          <Icon name="shield" size={20} />
        </div>
        <p className="loading-text">Verifying your workspace session...</p>
      </div>
    </main>
  );
}

function NotFoundPanel() {
  const { navigate } = useRouter();
  return (
    <section className="surface-panel" aria-labelledby="not-found-heading">
      <h1 id="not-found-heading" className="page-title">
        Page not found
      </h1>
      <p className="page-subtitle">
        The requested workspace route does not exist.
      </p>
      <div className="help-actions">
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => navigate("/")}
        >
          Return to dashboard
        </button>
      </div>
    </section>
  );
}

function ProtectedRedirect({ to }: { to: string }) {
  const { navigate } = useRouter();
  useEffect(() => {
    navigate(to, { replace: true });
  }, [navigate, to]);
  return <LoadingScreen />;
}

export function AppRoutes() {
  const { status, activeOrganization, sessionExpired } = useAuth();
  const { pathname, search } = useRouter();

  if (pathname === "/accept-invitation") {
    if (status === "loading") return <LoadingScreen />;
    return <AcceptInvitationPage />;
  }

  if (pathname === "/unauthorized") {
    return <UnauthorizedPage />;
  }

  if (pathname === "/login") {
    if (status === "loading") return <LoadingScreen />;
    return <LoginPage />;
  }

  if (pathname === "/register") {
    if (status === "loading") return <LoadingScreen />;
    return <RegisterPage />;
  }

  if (status === "loading") {
    return <LoadingScreen />;
  }

  if (status === "unauthenticated") {
    const params = new URLSearchParams();
    if (sessionExpired) params.set("expired", "1");
    const currentFull = `${pathname}${search}`;
    if (pathname !== "/" && pathname !== "/login") {
      params.set("next", currentFull);
    }
    const qs = params.toString();
    return <ProtectedRedirect to={qs ? `/login?${qs}` : "/login"} />;
  }

  if (!activeOrganization) {
    return <UnauthorizedPage />;
  }

  let pageContent: JSX.Element;
  if (pathname === "/") {
    pageContent = <DashboardPage />;
  } else if (pathname === "/documents") {
    pageContent = <DocumentsPage />;
  } else if (pathname === "/chat" || pathname.startsWith("/chat/")) {
    pageContent = <ChatPage />;
  } else if (pathname === "/organization") {
    pageContent = <OrganizationPage />;
  } else if (pathname === "/settings") {
    pageContent = <SettingsPage />;
  } else if (pathname === "/help") {
    pageContent = <HelpPage />;
  } else {
    pageContent = <NotFoundPanel />;
  }

  return <AppShell>{pageContent}</AppShell>;
}

export function App() {
  return (
    <RouterProvider>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </RouterProvider>
  );
}

export default App;
