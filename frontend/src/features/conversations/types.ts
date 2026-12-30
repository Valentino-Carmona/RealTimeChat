export type SidebarFilter = "all" | "dm" | "groups" | "unread";
export type GroupRole = "admin" | "member";
export type MembershipStatus = "active" | "left" | "removed";

export interface PartnerPresenceResponse {
  is_online: boolean;
  last_seen_at: string | null;
}

export interface PartnerPresence {
  readonly isOnline: boolean;
  readonly lastSeenAt: string | null;
}

export interface DirectoryUserEntry {
  id: string;
  display_name: string;
  username: string;
}

export interface GroupMemberResponse {
  id: string;
  display_name: string;
  username: string;
  role: GroupRole;
  joined_at: string;
}

export interface GroupDetailResponse {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  active_member_count: number;
  max_members: number;
  viewer_role: GroupRole;
  members: GroupMemberResponse[];
}

export interface CreateGroupRequest {
  name: string;
  description?: string | null;
  member_ids: string[];
}

export interface GroupSystemNoticeResponse {
  id: string;
  seq: number;
  conversation_id: string;
  kind: "system_notice";
  system_notice_type: string;
  sender_id: string;
  sender_display_name: string;
  body: string;
  created_at: string;
  edited_at?: string | null;
  is_deleted?: boolean;
  deleted_at?: string | null;
  quoted_message?: null;
}

export interface CreateGroupResponse {
  conversation: ConversationSummaryResponse;
  group: GroupDetailResponse;
  system_notice: GroupSystemNoticeResponse;
}

export interface UpdateGroupRequest {
  name: string;
  description?: string | null;
}

export interface UpdateGroupResponse {
  group: GroupDetailResponse;
  renamed: boolean;
  description_changed: boolean;
  system_notice: GroupSystemNoticeResponse | null;
}

export interface AddGroupMembersRequest {
  user_ids: string[];
}

export interface AddGroupMembersResponse {
  group: GroupDetailResponse;
  added_members: GroupMemberResponse[];
  system_notices: GroupSystemNoticeResponse[];
}

export interface RemoveGroupMemberResponse {
  group: GroupDetailResponse;
  removed_user_id: string;
  system_notice: GroupSystemNoticeResponse;
}

export interface UpdateGroupMemberRoleRequest {
  role: GroupRole;
}

export interface UpdateGroupMemberRoleResponse {
  group: GroupDetailResponse;
  member: GroupMemberResponse;
  changed: boolean;
  system_notice: GroupSystemNoticeResponse | null;
}

export interface LeaveGroupResponse {
  conversation: ConversationSummaryResponse;
  system_notice: GroupSystemNoticeResponse;
}

export interface RemoveDepartedGroupResponse {
  conversation_id: string;
  removed: boolean;
}

export interface DirectorySearchResponse {
  items: DirectoryUserEntry[];
}

export interface CombinedSearchResponse {
  conversations: ConversationSummaryResponse[];
  users: DirectoryUserEntry[];
}

export interface ConversationSummaryResponse {
  id: string;
  type: "dm" | "group";
  title?: string;
  partner: DirectoryUserEntry | null;
  created_at: string;
  last_message_at: string | null;
  effective_activity_at?: string;
  last_message_preview?: string | null;
  last_message_sender_id?: string | null;
  last_message_sender_display_name?: string | null;
  last_message_kind?: "user_message" | "system_notice" | null;
  unread_count?: number;
  first_unread_seq?: number | null;
  last_read_seq?: number | null;
  is_hidden?: boolean;
  is_blocked_by_me?: boolean;
  last_message_is_deleted?: boolean;
  can_modify_messages?: boolean;
  group_description?: string | null;
  active_member_count?: number | null;
  viewer_role?: GroupRole | null;
  membership_status?: MembershipStatus | null;
  partner_presence?: PartnerPresenceResponse | null;
}

export interface ConversationListResponse {
  items: ConversationSummaryResponse[];
  has_more?: boolean;
  next_cursor?: string | null;
}

export interface MarkReadResponse {
  conversation_id: string;
  last_read_seq: number | null;
  unread_count: number;
  first_unread_seq: number | null;
  last_read_at: string | null;
}

export interface OpenDmResponse {
  conversation: ConversationSummaryResponse;
  created: boolean;
}

export interface HideConversationResponse {
  conversation_id: string;
  is_hidden: boolean;
}

export interface ClearConversationResponse {
  conversation_id: string;
  cleared_at: string;
  cleared_before_seq: number;
  last_read_seq: number | null;
  unread_count: number;
}
