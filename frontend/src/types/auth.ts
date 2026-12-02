export type MembershipRole = "organization_admin" | "member";

export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface OrganizationSummary {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
}

export interface MembershipSummary {
  membership_id: string;
  organization_id: string;
  organization_name: string;
  role: MembershipRole;
  is_active: boolean;
  created_at: string;
}

export interface AuthMeResponse {
  user: UserSummary;
  active_organization: OrganizationSummary | null;
  memberships: MembershipSummary[];
}

export interface MessageResponse {
  message: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  email: string;
  full_name: string;
  password: string;
  organization_name: string;
}

export interface SwitchOrganizationPayload {
  organization_id: string;
}

export interface ChangePasswordPayload {
  current_password: string;
  new_password: string;
}

export interface AcceptInvitationPayload {
  invitation_token: string;
  full_name?: string;
  password?: string;
}
