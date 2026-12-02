import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import {
  buildMeResponse,
  installFetchRouter,
  jsonResponse,
  TEST_ORG_A,
  TEST_ORG_B,
} from "../test/mockApi";

import type { InvitationItem } from "../types/organization";

describe("Organization and RBAC UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/organization");
  });

  it("hides admin mutation controls for ordinary members and shows read-only directory", async () => {
    const memberMe = buildMeResponse("member", false);
    installFetchRouter((url) => {
      if (url === "/api/auth/me") return jsonResponse(memberMe);
      if (url.startsWith("/api/organizations/current/members")) {
        return jsonResponse({
          items: [
            {
              membership_id: "m1",
              user_id: memberMe.user.id,
              full_name: memberMe.user.full_name,
              email: memberMe.user.email,
              role: "member",
              is_active: true,
              created_at: "2026-12-01T10:00:00Z",
            },
          ],
          total: 1,
          limit: 100,
          offset: 0,
        });
      }
      return jsonResponse({ detail: "Forbidden" }, 403);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("Organization Members")).toBeInTheDocument();
    });

    expect(
      screen.queryByRole("heading", { name: /invitations/i })
    ).not.toBeInTheDocument();
    expect(
      screen.getByText(/administrator privileges are required/i)
    ).toBeInTheDocument();
  });

  it("supports admin invitations, permission errors, and organization switching", async () => {
    let adminMe = buildMeResponse("organization_admin", true);
    let invites: InvitationItem[] = [];

    installFetchRouter((url, init) => {
      if (url === "/api/auth/me") return jsonResponse(adminMe);
      if (url === "/api/auth/switch-organization" && init?.method === "POST") {
        adminMe = {
          ...adminMe,
          active_organization: TEST_ORG_B,
        };
        return jsonResponse(adminMe);
      }
      if (url.startsWith("/api/organizations/current/members") && init?.method === "PATCH") {
        return jsonResponse(
          { detail: "Cannot demote or deactivate the last active organization administrator." },
          409
        );
      }
      if (url.startsWith("/api/organizations/current/members")) {
        return jsonResponse({
          items: [
            {
              membership_id: "m-admin",
              user_id: adminMe.user.id,
              full_name: adminMe.user.full_name,
              email: adminMe.user.email,
              role: "organization_admin",
              is_active: true,
              created_at: "2026-12-01T10:00:00Z",
            },
          ],
          total: 1,
          limit: 100,
          offset: 0,
        });
      }
      if (url.startsWith("/api/organizations/current/invitations") && (!init?.method || init.method === "GET")) {
        return jsonResponse({
          items: invites,
          total: invites.length,
          limit: 100,
          offset: 0,
        });
      }
      if (url === "/api/organizations/current/invitations" && init?.method === "POST") {
        const created = {
          id: "inv-1",
          organization_id: TEST_ORG_A.id,
          email: "newcomer@acme.example",
          role: "member" as const,
          expires_at: "2026-12-03T10:00:00Z",
          accepted_at: null,
          revoked_at: null,
          created_at: "2026-12-01T10:00:00Z",
          invitation_token: "single-use-invite-token-xyz",
        };
        invites = [created];
        return jsonResponse(created, 201);
      }
      return jsonResponse({}, 404);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /invitations/i })).toBeInTheDocument();
    });

    // Last-admin guard surfaced clearly from backend error
    const deactivateBtn = await screen.findByRole("button", {
      name: /^deactivate$/i,
    });
    fireEvent.click(deactivateBtn);
    expect(
      await screen.findByText(/last active organization administrator/i)
    ).toBeInTheDocument();

    // Admin creates invitation & sees single-use token
    fireEvent.change(screen.getByLabelText(/invitee email/i), {
      target: { value: "newcomer@acme.example" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create invitation/i }));
    expect(
      await screen.findByText("single-use-invite-token-xyz")
    ).toBeInTheDocument();

    // Switch active organization
    fireEvent.click(screen.getByRole("button", { name: /switch workspace/i }));
    expect(
      await screen.findByText(/switched active workspace to "acme security"/i)
    ).toBeInTheDocument();
  });
});
