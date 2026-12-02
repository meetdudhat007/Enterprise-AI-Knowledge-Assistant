import { useCallback, useEffect, useState } from "react";
import { Badge, type BadgeTone } from "../components/ui/Badge";
import { Banner } from "../components/ui/Banner";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { EmptyState } from "../components/ui/EmptyState";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../context/AuthContext";
import { useRouter } from "../hooks/useRouter";
import {
  createOrganizationInvitation,
  listOrganizationInvitations,
  listOrganizationMembers,
  revokeOrganizationInvitation,
  updateOrganizationMember,
} from "../services/api";
import type { MembershipRole } from "../types/auth";
import type {
  CreateInvitationResponse,
  InvitationItem,
  OrganizationMemberItem,
} from "../types/organization";
import { formatDateTime } from "../utils/format";

function invitationStatus(inv: InvitationItem): {
  label: string;
  tone: BadgeTone;
} {
  if (inv.accepted_at) return { label: "Accepted", tone: "success" };
  if (inv.revoked_at) return { label: "Revoked", tone: "error" };
  if (new Date(inv.expires_at).getTime() <= Date.now()) {
    return { label: "Expired", tone: "warning" };
  }
  return { label: "Pending", tone: "accent" };
}

export function OrganizationPage() {
  const {
    user,
    activeOrganization,
    memberships,
    currentMembership,
    isAdmin,
    switchOrganization,
  } = useAuth();
  const { navigate } = useRouter();

  const [members, setMembers] = useState<OrganizationMemberItem[]>([]);
  const [invitations, setInvitations] = useState<InvitationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [switchingOrgId, setSwitchingOrgId] = useState<string | null>(null);
  const [busyMemberId, setBusyMemberId] = useState<string | null>(null);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<MembershipRole>("member");
  const [inviting, setInviting] = useState(false);
  const [createdInvite, setCreatedInvite] =
    useState<CreateInvitationResponse | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<InvitationItem | null>(null);
  const [revoking, setRevoking] = useState(false);

  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const loadOrganizationData = useCallback(async () => {
    if (!activeOrganization) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    try {
      const membersPromise = listOrganizationMembers(100, 0);
      const invitesPromise = isAdmin
        ? listOrganizationInvitations(100, 0)
        : Promise.resolve(null);
      const [membersRes, invitesRes] = await Promise.all([
        membersPromise,
        invitesPromise,
      ]);
      setMembers(membersRes.items);
      setInvitations(invitesRes ? invitesRes.items : []);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Unable to load organization details."
      );
    } finally {
      setLoading(false);
    }
  }, [activeOrganization, isAdmin]);

  useEffect(() => {
    void loadOrganizationData();
  }, [loadOrganizationData]);

  const handleSwitchOrg = async (orgId: string) => {
    if (orgId === activeOrganization?.id || switchingOrgId) return;
    setSwitchingOrgId(orgId);
    setErrorMessage(null);
    setSuccessMessage(null);
    setCreatedInvite(null);
    try {
      const updated = await switchOrganization(orgId);
      setSuccessMessage(
        `Switched active workspace to "${updated.active_organization?.name ?? "selected organization"}".`
      );
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to switch organization."
      );
    } finally {
      setSwitchingOrgId(null);
    }
  };

  const handleMemberUpdate = async (
    member: OrganizationMemberItem,
    patch: { role?: MembershipRole; is_active?: boolean }
  ) => {
    if (busyMemberId) return;
    setBusyMemberId(member.membership_id);
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      const updated = await updateOrganizationMember(
        member.membership_id,
        patch
      );
      setMembers((prev) =>
        prev.map((m) =>
          m.membership_id === updated.membership_id ? updated : m
        )
      );
      setSuccessMessage(`Updated membership for ${updated.full_name}.`);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Unable to update member permissions."
      );
    } finally {
      setBusyMemberId(null);
    }
  };

  const handleCreateInvitation = async (event: React.FormEvent) => {
    event.preventDefault();
    if (inviting) return;
    const cleanEmail = inviteEmail.trim();
    if (!cleanEmail || !cleanEmail.includes("@")) {
      setErrorMessage("Enter a valid email address to invite.");
      return;
    }

    setInviting(true);
    setErrorMessage(null);
    setSuccessMessage(null);
    setCreatedInvite(null);
    try {
      const res = await createOrganizationInvitation({
        email: cleanEmail,
        role: inviteRole,
      });
      setCreatedInvite(res);
      setInviteEmail("");
      setSuccessMessage(`Invitation created for ${res.email}.`);
      await loadOrganizationData();
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Failed to create invitation."
      );
    } finally {
      setInviting(false);
    }
  };

  const handleConfirmRevoke = async () => {
    if (!revokeTarget || revoking) return;
    setRevoking(true);
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      const updated = await revokeOrganizationInvitation(revokeTarget.id);
      setInvitations((prev) =>
        prev.map((inv) => (inv.id === updated.id ? updated : inv))
      );
      setSuccessMessage(`Revoked invitation for ${updated.email}.`);
      setRevokeTarget(null);
    } catch (error) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to revoke invitation."
      );
      setRevokeTarget(null);
    } finally {
      setRevoking(false);
    }
  };

  return (
    <div className="page-stack">
      <div className="page-header-row">
        <div>
          <h1 className="page-title">Organization &amp; Workspace</h1>
          <p className="page-subtitle">
            Manage workspace membership and tenant boundaries. Your role in{" "}
            <strong>{activeOrganization?.name}</strong> is{" "}
            <strong>
              {currentMembership?.role === "organization_admin"
                ? "Organization Admin"
                : "Member"}
            </strong>
            .
          </p>
        </div>
        <div className="page-header-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => navigate("/accept-invitation")}
          >
            Join via Invitation Token
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={loading}
            onClick={() => void loadOrganizationData()}
          >
            <Icon name="refresh" size={16} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {successMessage && (
        <Banner tone="success" onDismiss={() => setSuccessMessage(null)}>
          {successMessage}
        </Banner>
      )}
      {errorMessage && (
        <Banner tone="error" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Banner>
      )}

      <section className="surface-panel" aria-labelledby="workspaces-heading">
        <div className="panel-header">
          <h2 id="workspaces-heading" className="panel-title">
            Your Workspaces ({memberships.length})
          </h2>
        </div>
        <div className="workspace-cards-grid">
          {memberships.map((m) => {
            const isCurrent = m.organization_id === activeOrganization?.id;
            return (
              <div
                key={m.membership_id}
                className={`workspace-item-card ${
                  isCurrent ? "workspace-item-card--active" : ""
                }`}
              >
                <div className="workspace-item-top">
                  <strong>{m.organization_name}</strong>
                  <Badge tone={isCurrent ? "accent" : "neutral"}>
                    {isCurrent ? "Active" : m.is_active ? "Member" : "Inactive"}
                  </Badge>
                </div>
                <p className="muted-copy">
                  Role:{" "}
                  {m.role === "organization_admin"
                    ? "Organization Admin"
                    : "Member"}
                </p>
                {!isCurrent && m.is_active && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    disabled={switchingOrgId === m.organization_id}
                    onClick={() => void handleSwitchOrg(m.organization_id)}
                  >
                    {switchingOrgId === m.organization_id
                      ? "Switching..."
                      : "Switch workspace"}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <section
        className="surface-panel surface-panel--flush"
        aria-labelledby="members-heading"
      >
        <div className="panel-header panel-padding">
          <div>
            <h2 id="members-heading" className="panel-title">
              Organization Members
            </h2>
            <p className="muted-copy">
              {isAdmin
                ? "Administrators can update member roles and active status. Documents remain private to each owner."
                : "Read-only member directory. Administrator privileges are required to modify roles or invite users."}
            </p>
          </div>
        </div>

        {loading ? (
          <div className="panel-padding">
            <p className="muted-copy">Loading members...</p>
          </div>
        ) : members.length === 0 ? (
          <div className="panel-padding">
            <EmptyState
              icon="organization"
              title="No members found"
              description="No memberships were returned for the active organization."
            />
          </div>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Member</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Joined</th>
                  {isAdmin && <th className="table-actions-col">Manage</th>}
                </tr>
              </thead>
              <tbody>
                {members.map((member) => {
                  const isSelf = member.user_id === user?.id;
                  const busy = busyMemberId === member.membership_id;
                  return (
                    <tr key={member.membership_id}>
                      <td>
                        <strong>{member.full_name}</strong>
                        {isSelf && (
                          <span className="self-tag"> (You)</span>
                        )}
                      </td>
                      <td>{member.email}</td>
                      <td>
                        {isAdmin ? (
                          <select
                            aria-label={`Role for ${member.full_name}`}
                            className="form-select form-select--compact"
                            value={member.role}
                            disabled={busy}
                            onChange={(e) =>
                              void handleMemberUpdate(member, {
                                role: e.target.value as MembershipRole,
                              })
                            }
                          >
                            <option value="member">Member</option>
                            <option value="organization_admin">
                              Organization Admin
                            </option>
                          </select>
                        ) : (
                          <Badge
                            tone={
                              member.role === "organization_admin"
                                ? "accent"
                                : "neutral"
                            }
                          >
                            {member.role === "organization_admin"
                              ? "Admin"
                              : "Member"}
                          </Badge>
                        )}
                      </td>
                      <td>
                        <Badge tone={member.is_active ? "success" : "error"}>
                          {member.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </td>
                      <td>{formatDateTime(member.created_at)}</td>
                      {isAdmin && (
                        <td className="table-actions-col">
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            disabled={busy}
                            onClick={() =>
                              void handleMemberUpdate(member, {
                                is_active: !member.is_active,
                              })
                            }
                          >
                            {member.is_active ? "Deactivate" : "Reactivate"}
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {isAdmin && (
        <section className="surface-panel" aria-labelledby="invitations-heading">
          <div className="panel-header">
            <div>
              <h2 id="invitations-heading" className="panel-title">
                Invitations
              </h2>
              <p className="muted-copy">
                Generate single-use expiring tokens for colleagues to join{" "}
                <strong>{activeOrganization?.name}</strong>.
              </p>
            </div>
          </div>

          <form
            className="invite-form"
            onSubmit={(e) => void handleCreateInvitation(e)}
            noValidate
          >
            <div className="invite-form-fields">
              <div className="form-field">
                <label htmlFor="invite-email-input" className="form-label">
                  Invitee email
                </label>
                <input
                  id="invite-email-input"
                  type="email"
                  className="form-input"
                  placeholder="colleague@company.com"
                  value={inviteEmail}
                  disabled={inviting}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  required
                />
              </div>
              <div className="form-field">
                <label htmlFor="invite-role-select" className="form-label">
                  Role
                </label>
                <select
                  id="invite-role-select"
                  className="form-select"
                  value={inviteRole}
                  disabled={inviting}
                  onChange={(e) =>
                    setInviteRole(e.target.value as MembershipRole)
                  }
                >
                  <option value="member">Member</option>
                  <option value="organization_admin">Organization Admin</option>
                </select>
              </div>
              <div className="invite-submit-wrap">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={inviting}
                >
                  {inviting ? "Sending..." : "Create Invitation"}
                </button>
              </div>
            </div>
          </form>

          {createdInvite && (
            <div className="token-reveal-box" role="status">
              <strong>Single-use invitation token (shown once)</strong>
              <p className="muted-copy">
                Share this token securely with {createdInvite.email}. It expires{" "}
                {formatDateTime(createdInvite.expires_at)}.
              </p>
              <code className="token-code-block">
                {createdInvite.invitation_token}
              </code>
            </div>
          )}

          {invitations.length === 0 ? (
            <p className="muted-copy">No invitations created yet.</p>
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Email</th>
                    <th>Role</th>
                    <th>Status</th>
                    <th>Expires</th>
                    <th className="table-actions-col">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {invitations.map((inv) => {
                    const st = invitationStatus(inv);
                    const canRevoke =
                      !inv.accepted_at &&
                      !inv.revoked_at &&
                      new Date(inv.expires_at).getTime() > Date.now();
                    return (
                      <tr key={inv.id}>
                        <td>{inv.email}</td>
                        <td>
                          {inv.role === "organization_admin"
                            ? "Organization Admin"
                            : "Member"}
                        </td>
                        <td>
                          <Badge tone={st.tone}>{st.label}</Badge>
                        </td>
                        <td>{formatDateTime(inv.expires_at)}</td>
                        <td className="table-actions-col">
                          {canRevoke ? (
                            <button
                              type="button"
                              className="btn btn-danger-outline btn-xs"
                              onClick={() => setRevokeTarget(inv)}
                            >
                              Revoke
                            </button>
                          ) : (
                            <span className="muted-copy">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <ConfirmDialog
        open={revokeTarget !== null}
        title="Revoke invitation"
        description={
          revokeTarget
            ? `Revoke the pending invitation for ${revokeTarget.email}? The token will no longer be accepted.`
            : ""
        }
        confirmLabel="Revoke invitation"
        busy={revoking}
        onConfirm={() => void handleConfirmRevoke()}
        onCancel={() => setRevokeTarget(null)}
      />
    </div>
  );
}
