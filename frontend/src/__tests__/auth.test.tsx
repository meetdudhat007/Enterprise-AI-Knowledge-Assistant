import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { buildMeResponse, installFetchRouter, jsonResponse } from "../test/mockApi";

describe("Authentication and route protection", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/");
  });

  it("redirects unauthenticated users to login and validates/handles login errors and success", async () => {
    const me = buildMeResponse("member");
    let loggedIn = false;

    const fetchSpy = installFetchRouter((url, init) => {
      if (url === "/api/auth/me") {
        return loggedIn
          ? jsonResponse(me)
          : jsonResponse({ detail: "Not authenticated." }, 401);
      }
      if (url === "/api/auth/login" && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as {
          email: string;
          password: string;
        };
        if (body.password !== "correct-passphrase-123") {
          return jsonResponse({ detail: "Invalid email or password." }, 401);
        }
        loggedIn = true;
        return jsonResponse(me);
      }
      if (url.startsWith("/api/documents")) {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      if (url.startsWith("/api/conversations")) {
        return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
      }
      return jsonResponse({ detail: "Unexpected route" }, 404);
    });

    window.history.replaceState(null, "", "/documents");
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /sign in to your workspace/i })).toBeInTheDocument();
    });
    expect(window.location.pathname).toBe("/login");

    // Client-side validation for invalid email
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "invalid-email" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(
      await screen.findByText(/please enter a valid work email address/i)
    ).toBeInTheDocument();

    // Backend invalid credentials handling
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "alex@acme.example" },
    });
    fireEvent.change(screen.getByLabelText(/password/i), {
      target: { value: "wrong-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^sign in$/i }));
    expect(await screen.findByText("Invalid email or password.")).toBeInTheDocument();

    // Successful login redirects to originally requested /documents route
    fireEvent.change(screen.getByLabelText(/password/i), {
      target: { value: "correct-passphrase-123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^sign in$/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "My Documents" })).toBeInTheDocument();
    });
    expect(window.location.pathname).toBe("/documents");
    expect(fetchSpy).toHaveBeenCalled();
  });

  it("handles logout with CSRF header and session expiration gracefully", async () => {
    const me = buildMeResponse("member");
    let expired = false;

    const fetchSpy = installFetchRouter((url, init) => {
      if (url === "/api/auth/me") {
        return jsonResponse(me);
      }
      if (url.startsWith("/api/documents")) {
        if (expired) {
          return jsonResponse({ detail: "Session expired." }, 401);
        }
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      if (url.startsWith("/api/conversations")) {
        return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
      }
      if (url === "/api/auth/logout" && init?.method === "POST") {
        const headers = new Headers(init.headers);
        expect(headers.get("X-CSRF-Token")).toBe("test-csrf-token");
        return jsonResponse({ message: "Logged out successfully." });
      }
      return jsonResponse({ detail: "Not found" }, 404);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /welcome back, alex/i })).toBeInTheDocument();
    });

    // Trigger mid-session 401 expiration on refresh
    expired = true;
    fireEvent.click(screen.getByRole("button", { name: /refresh/i }));
    await waitFor(() => {
      expect(
        screen.getByText(/your session expired or was revoked/i)
      ).toBeInTheDocument();
    });
    expect(window.location.pathname).toBe("/login");

    // Verify CSRF logout path cleanly when authenticated
    expired = false;
    window.history.replaceState(null, "", "/");
    render(<App />);
    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: /sign out/i }).length).toBeGreaterThan(0);
    });
    fireEvent.click(screen.getAllByRole("button", { name: /sign out/i })[0]);
    await waitFor(() => {
      expect(
        fetchSpy.mock.calls.some(([calledUrl]) => String(calledUrl).endsWith("/api/auth/logout"))
      ).toBe(true);
    });
  });

  it("validates registration inputs and submits new workspace registration", async () => {
    const me = buildMeResponse("organization_admin");
    installFetchRouter((url, init) => {
      if (url === "/api/auth/me") {
        return jsonResponse({ detail: "Not authenticated." }, 401);
      }
      if (url === "/api/auth/register" && init?.method === "POST") {
        return jsonResponse(me, 201);
      }
      if (url.startsWith("/api/documents")) {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      if (url.startsWith("/api/conversations")) {
        return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
      }
      return jsonResponse({}, 404);
    });

    window.history.replaceState(null, "", "/register");
    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /create your organization/i })
      ).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/organization name/i), {
      target: { value: "Acme Operations" },
    });
    fireEvent.change(screen.getByLabelText(/full name/i), {
      target: { value: "Alex Morgan" },
    });
    fireEvent.change(screen.getByLabelText(/work email/i), {
      target: { value: "alex@acme.example" },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "short" },
    });
    fireEvent.change(screen.getByLabelText(/confirm password/i), {
      target: { value: "short" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create workspace/i }));
    expect(
      await screen.findByText(/at least 12 characters/i)
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "secure-passphrase-12345" },
    });
    fireEvent.change(screen.getByLabelText(/confirm password/i), {
      target: { value: "secure-passphrase-12345" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create workspace/i }));

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /welcome back, alex/i })
      ).toBeInTheDocument();
    });
  });

  it("keeps authenticated user on protected route on successful session bootstrap", async () => {
    const me = buildMeResponse("member");
    installFetchRouter((url) => {
      if (url === "/api/auth/me") return jsonResponse(me);
      if (url.startsWith("/api/documents")) {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      return jsonResponse({}, 404);
    });

    window.history.replaceState(null, "", "/documents");
    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "My Documents" })
      ).toBeInTheDocument();
    });
    expect(window.location.pathname).toBe("/documents");
  });

  it("shows retry screen without redirecting to login on network failure and recovers on retry", async () => {
    const me = buildMeResponse("member");
    let meAttempts = 0;

    installFetchRouter((url) => {
      if (url === "/api/auth/me") {
        meAttempts += 1;
        if (meAttempts === 1) {
          return Promise.reject(new TypeError("Failed to fetch"));
        }
        return jsonResponse(me);
      }
      if (url.startsWith("/api/documents")) {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      return jsonResponse({}, 404);
    });

    window.history.replaceState(null, "", "/documents");
    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /unable to verify session/i })
      ).toBeInTheDocument();
    });
    expect(window.location.pathname).toBe("/documents");
    expect(
      screen.getByText(/unable to reach the server/i)
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: /sign in to your workspace/i })
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /retry connection/i }));

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "My Documents" })
      ).toBeInTheDocument();
    });
    expect(meAttempts).toBe(2);
    expect(window.location.pathname).toBe("/documents");
  });

  it("shows retry screen without redirecting to login on HTTP 500 during bootstrap and recovers on retry", async () => {
    const me = buildMeResponse("organization_admin");
    let failServer = true;

    installFetchRouter((url) => {
      if (url === "/api/auth/me") {
        if (failServer) {
          return jsonResponse({ detail: "Internal server error" }, 500);
        }
        return jsonResponse(me);
      }
      if (url.startsWith("/api/documents")) {
        return jsonResponse({ items: [], total: 0, limit: 50, offset: 0 });
      }
      if (url.startsWith("/api/conversations")) {
        return jsonResponse({ items: [], total: 0, limit: 20, offset: 0 });
      }
      return jsonResponse({}, 404);
    });

    window.history.replaceState(null, "", "/");
    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /unable to verify session/i })
      ).toBeInTheDocument();
    });
    expect(window.location.pathname).toBe("/");
    expect(
      screen.getByText(/server encountered an error while verifying your session/i)
    ).toBeInTheDocument();

    failServer = false;
    fireEvent.click(screen.getByRole("button", { name: /retry connection/i }));

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /welcome back, alex/i })
      ).toBeInTheDocument();
    });
  });

  it("shows retry screen on HTTP 503 during /accept-invitation bootstrap and recovers on retry", async () => {
    const me = buildMeResponse("member");
    let unavailable = true;

    installFetchRouter((url) => {
      if (url === "/api/auth/me") {
        return unavailable
          ? jsonResponse({ detail: "Service temporarily unavailable" }, 503)
          : jsonResponse(me);
      }
      return jsonResponse({}, 404);
    });

    window.history.replaceState(null, "", "/accept-invitation?token=tok123");
    render(<App />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /unable to verify session/i })
      ).toBeInTheDocument();
    });
    expect(window.location.pathname).toBe("/accept-invitation");

    unavailable = false;
    fireEvent.click(screen.getByRole("button", { name: /retry connection/i }));

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /join an organization workspace/i })
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/signed in as alex@acme\.example/i)).toBeInTheDocument();
  });
});
