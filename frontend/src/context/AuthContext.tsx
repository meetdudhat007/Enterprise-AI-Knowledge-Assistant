import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  acceptInvitation as apiAcceptInvitation,
  ApiError,
  changePassword as apiChangePassword,
  getCurrentSession,
  loginUser,
  logoutUser,
  registerOrganizationAdmin,
  subscribeToUnauthorized,
  switchOrganization as apiSwitchOrganization,
} from "../services/api";
import type {
  AcceptInvitationPayload,
  AuthMeResponse,
  ChangePasswordPayload,
  LoginPayload,
  MembershipSummary,
  OrganizationSummary,
  RegisterPayload,
  UserSummary,
} from "../types/auth";

export type AuthStatus =
  | "loading"
  | "authenticated"
  | "unauthenticated"
  | "error";

interface AuthContextValue {
  status: AuthStatus;
  user: UserSummary | null;
  activeOrganization: OrganizationSummary | null;
  memberships: MembershipSummary[];
  currentMembership: MembershipSummary | null;
  isAdmin: boolean;
  sessionExpired: boolean;
  bootstrapError: string | null;
  retryingSession: boolean;
  clearSessionExpired: () => void;
  refreshSession: () => Promise<AuthMeResponse | null>;
  login: (payload: LoginPayload) => Promise<AuthMeResponse>;
  register: (payload: RegisterPayload) => Promise<AuthMeResponse>;
  logout: () => Promise<void>;
  switchOrganization: (organizationId: string) => Promise<AuthMeResponse>;
  changePassword: (payload: ChangePasswordPayload) => Promise<string>;
  acceptInvitation: (
    payload: AcceptInvitationPayload
  ) => Promise<AuthMeResponse>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [me, setMe] = useState<AuthMeResponse | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [bootstrapError, setBootstrapError] = useState<string | null>(null);
  const [retryingSession, setRetryingSession] = useState(false);

  const refreshSession = useCallback(async (): Promise<AuthMeResponse | null> => {
    setRetryingSession(true);
    setBootstrapError(null);
    try {
      const response = await getCurrentSession(false);
      setMe(response);
      setStatus("authenticated");
      setSessionExpired(false);
      setBootstrapError(null);
      return response;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setMe(null);
        setStatus("unauthenticated");
        setBootstrapError(null);
        return null;
      }
      const message =
        error instanceof ApiError && error.isNetworkError
          ? error.message
          : error instanceof ApiError && error.status >= 500
            ? "The server encountered an error while verifying your session. Please retry."
            : error instanceof Error && error.message
              ? error.message
              : "Unable to verify your workspace session right now.";
      setMe(null);
      setStatus("error");
      setBootstrapError(message);
      return null;
    } finally {
      setRetryingSession(false);
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  useEffect(() => {
    return subscribeToUnauthorized(() => {
      setMe((prev) => {
        if (prev !== null) {
          setSessionExpired(true);
        }
        return null;
      });
      setBootstrapError(null);
      setStatus("unauthenticated");
    });
  }, []);

  const login = useCallback(async (payload: LoginPayload) => {
    const response = await loginUser(payload);
    setMe(response);
    setStatus("authenticated");
    setSessionExpired(false);
    setBootstrapError(null);
    return response;
  }, []);

  const register = useCallback(async (payload: RegisterPayload) => {
    const response = await registerOrganizationAdmin(payload);
    setMe(response);
    setStatus("authenticated");
    setSessionExpired(false);
    setBootstrapError(null);
    return response;
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } catch (error) {
      // If session already expired on the backend, still clear local auth state cleanly
      if (!(error instanceof ApiError && (error.status === 401 || error.status === 403))) {
        throw error;
      }
    } finally {
      setMe(null);
      setStatus("unauthenticated");
      setSessionExpired(false);
      setBootstrapError(null);
    }
  }, []);

  const switchOrganization = useCallback(async (organizationId: string) => {
    const response = await apiSwitchOrganization({
      organization_id: organizationId,
    });
    setMe(response);
    setStatus("authenticated");
    return response;
  }, []);

  const changePassword = useCallback(
    async (payload: ChangePasswordPayload): Promise<string> => {
      const res = await apiChangePassword(payload);
      // Backend revokes all sessions and clears cookies on password change
      setMe(null);
      setStatus("unauthenticated");
      setSessionExpired(false);
      setBootstrapError(null);
      return res.message;
    },
    []
  );

  const acceptInvitation = useCallback(
    async (payload: AcceptInvitationPayload) => {
      const response = await apiAcceptInvitation(payload);
      setMe(response);
      setStatus("authenticated");
      setSessionExpired(false);
      setBootstrapError(null);
      return response;
    },
    []
  );

  const clearSessionExpired = useCallback(() => {
    setSessionExpired(false);
  }, []);

  const currentMembership = useMemo(() => {
    if (!me?.active_organization) return null;
    return (
      me.memberships.find(
        (m) => m.organization_id === me.active_organization?.id && m.is_active
      ) ?? null
    );
  }, [me]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user: me?.user ?? null,
      activeOrganization: me?.active_organization ?? null,
      memberships: me?.memberships ?? [],
      currentMembership,
      isAdmin: currentMembership?.role === "organization_admin",
      sessionExpired,
      bootstrapError,
      retryingSession,
      clearSessionExpired,
      refreshSession,
      login,
      register,
      logout,
      switchOrganization,
      changePassword,
      acceptInvitation,
    }),
    [
      status,
      me,
      currentMembership,
      sessionExpired,
      bootstrapError,
      retryingSession,
      clearSessionExpired,
      refreshSession,
      login,
      register,
      logout,
      switchOrganization,
      changePassword,
      acceptInvitation,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return ctx;
}
