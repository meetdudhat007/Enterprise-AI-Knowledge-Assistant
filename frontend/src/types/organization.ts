import type { MembershipRole } from "./auth";

export interface OrganizationMemberItem {
  membership_id: string;
  user_id: string;
  full_name: string;
  email: string;
  role: MembershipRole;
  is_active: boolean;
  created_at: string;
}

export interface PaginatedMembersResponse {
  items: OrganizationMemberItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface UpdateMembershipPayload {
  role?: MembershipRole;
  is_active?: boolean;
}

export interface CreateInvitationPayload {
  email: string;
  role: MembershipRole;
}

export interface CreateInvitationResponse {
  id: string;
  organization_id: string;
  email: string;
  role: MembershipRole;
  expires_at: string;
  created_at: string;
  invitation_token: string;
}

export interface InvitationItem {
  id: string;
  organization_id: string;
  email: string;
  role: MembershipRole;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface InvitationListResponse {
  items: InvitationItem[];
  total: number;
  limit: number;
  offset: number;
}
