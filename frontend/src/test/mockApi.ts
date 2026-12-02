import { vi } from "vitest";
import type { AuthMeResponse, MembershipRole } from "../types/auth";

export const TEST_ORG_A = {
  id: "11111111-1111-1111-1111-111111111111",
  name: "Acme Operations",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

export const TEST_ORG_B = {
  id: "22222222-2222-2222-2222-222222222222",
  name: "Acme Security",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

export function buildMeResponse(
  role: MembershipRole = "organization_admin",
  multiOrg = false
): AuthMeResponse {
  const memberships = [
    {
      membership_id: "33333333-3333-3333-3333-333333333331",
      organization_id: TEST_ORG_A.id,
      organization_name: TEST_ORG_A.name,
      role,
      is_active: true,
      created_at: "2026-12-01T10:00:00Z",
    },
  ];
  if (multiOrg) {
    memberships.push({
      membership_id: "33333333-3333-3333-3333-333333333332",
      organization_id: TEST_ORG_B.id,
      organization_name: TEST_ORG_B.name,
      role: "member",
      is_active: true,
      created_at: "2026-12-01T10:00:00Z",
    });
  }
  return {
    user: {
      id: "44444444-4444-4444-4444-444444444444",
      email: "alex@acme.example",
      full_name: "Alex Morgan",
      is_active: true,
      created_at: "2026-12-01T10:00:00Z",
    },
    active_organization: TEST_ORG_A,
    memberships,
  };
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function installFetchRouter(
  handler: (url: string, init?: RequestInit) => Response | Promise<Response>
) {
  document.cookie = "eaka_csrf=test-csrf-token; path=/";
  const spy = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async (input, init) => {
      const rawUrl =
        typeof input === "string"
          ? input
          : input instanceof URL
            ? input.toString()
            : input.url;
      const parsed = new URL(rawUrl, "http://localhost");
      return handler(`${parsed.pathname}${parsed.search}`, init);
    });
  return spy;
}
