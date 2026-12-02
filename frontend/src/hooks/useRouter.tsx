import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

interface RouterContextValue {
  pathname: string;
  search: string;
  navigate: (to: string, options?: { replace?: boolean }) => void;
}

const RouterContext = createContext<RouterContextValue | null>(null);

function normalizeDestination(to: string): { pathname: string; search: string } {
  const url = new URL(to, window.location.origin);
  return {
    pathname: url.pathname || "/",
    search: url.search || "",
  };
}

export function RouterProvider({ children }: { children: ReactNode }) {
  const [locationState, setLocationState] = useState(() => ({
    pathname: window.location.pathname || "/",
    search: window.location.search || "",
  }));

  useEffect(() => {
    const handlePopState = () => {
      setLocationState({
        pathname: window.location.pathname || "/",
        search: window.location.search || "",
      });
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const navigate = useCallback(
    (to: string, options?: { replace?: boolean }) => {
      const next = normalizeDestination(to);
      const nextFull = `${next.pathname}${next.search}`;
      const currentFull = `${window.location.pathname}${window.location.search}`;
      if (nextFull !== currentFull) {
        if (options?.replace) {
          window.history.replaceState(null, "", nextFull);
        } else {
          window.history.pushState(null, "", nextFull);
        }
      }
      setLocationState(next);
    },
    []
  );

  const value = useMemo(
    () => ({
      pathname: locationState.pathname,
      search: locationState.search,
      navigate,
    }),
    [locationState.pathname, locationState.search, navigate]
  );

  return (
    <RouterContext.Provider value={value}>{children}</RouterContext.Provider>
  );
}

export function useRouter(): RouterContextValue {
  const ctx = useContext(RouterContext);
  if (!ctx) {
    throw new Error("useRouter must be used inside RouterProvider.");
  }
  return ctx;
}
