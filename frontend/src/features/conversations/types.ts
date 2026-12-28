export type SidebarFilter = "all" | "dm" | "groups" | "unread";

export interface DirectoryUserEntry {
  id: string;
  display_name: string;
  username: string;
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
  partner: DirectoryUserEntry;
  created_at: string;
  last_message_at: string | null;
  effective_activity_at?: string;
  last_message_preview?: string | null;
  last_message_sender_id?: string | null;
  unread_count?: number;
  first_unread_seq?: number | null;
  last_read_seq?: number | null;
  is_hidden?: boolean;
  is_blocked_by_me?: boolean;
  last_message_is_deleted?: boolean;
  can_modify_messages?: boolean;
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
