import type { BlockedUserEntry } from "../blocking/types";
import type {
  DirectoryUserEntry,
  GroupMemberResponse,
  GroupRole,
  MembershipStatus,
} from "../conversations/types";

export interface EventEnvelope<TType extends string, TPayload> {
  v: 1;
  type: TType;
  event_id: string;
  occurred_at: string;
  payload: TPayload;
}

export interface PingClientFrame {
  v: 1;
  type: "ping";
}

export interface TypingStartClientFrame {
  v: 1;
  type: "typing_start";
  payload: {
    conversation_id: string;
  };
}

export interface TypingStopClientFrame {
  v: 1;
  type: "typing_stop";
  payload: {
    conversation_id: string;
  };
}

export type RealtimeClientFrame =
  | PingClientFrame
  | TypingStartClientFrame
  | TypingStopClientFrame;

export type ReceiptStatusPayload = "sent" | "delivered" | "read";

export interface PartnerPresencePayload {
  is_online: boolean;
  last_seen_at: string | null;
}

export interface RealtimeConversationSummary {
  id: string;
  type: "dm" | "group";
  title: string;
  partner: DirectoryUserEntry | null;
  created_at: string;
  last_message_at: string | null;
  effective_activity_at: string;
  last_message_preview: string | null;
  last_message_sender_id: string | null;
  last_message_sender_display_name?: string | null;
  last_message_kind?: "user_message" | "system_notice" | null;
  unread_count: number;
  first_unread_seq: number | null;
  last_read_seq: number | null;
  is_blocked_by_me?: boolean;
  last_message_is_deleted?: boolean;
  can_modify_messages?: boolean;
  group_description?: string | null;
  active_member_count?: number | null;
  viewer_role?: GroupRole | null;
  membership_status?: MembershipStatus | null;
  partner_presence?: PartnerPresencePayload | null;
}

export interface RealtimeQuotedMessage {
  id: string;
  seq: number;
  sender_id: string | null;
  sender_display_name: string | null;
  body_snippet: string | null;
  is_deleted: boolean | null;
  is_visible_to_viewer: boolean;
}

export interface RealtimeMessagePayload {
  id: string;
  seq: number;
  conversation_id: string;
  kind?: "user_message" | "system_notice";
  system_notice_type?: string | null;
  sender_id: string;
  sender_display_name: string;
  body: string;
  created_at: string;
  edited_at?: string | null;
  is_deleted?: boolean;
  deleted_at?: string | null;
  quoted_message?: RealtimeQuotedMessage | null;
  receipt_status?: ReceiptStatusPayload | null;
}

export interface ConnectedPayload {
  server_time: string;
}

export type PongPayload = Record<string, never>;

export interface MessageCreatedPayload {
  conversation: RealtimeConversationSummary;
  message: RealtimeMessagePayload;
}

export interface ReadStateUpdatedPayload {
  conversation_id: string;
  last_read_seq: number | null;
  unread_count: number;
  first_unread_seq: number | null;
  last_read_at: string | null;
}

export interface DmHiddenPayload {
  conversation_id: string;
}

export interface DmUnhiddenPayload {
  conversation: RealtimeConversationSummary;
}

export interface DmClearedPayload {
  conversation_id: string;
  cleared_at: string;
  cleared_before_seq: number;
  last_read_seq: number | null;
  unread_count: number;
}

export interface UserBlockedPayload {
  blocked_user: BlockedUserEntry;
}

export interface UserUnblockedPayload {
  unblocked_user_id: string;
}

export interface EditedMessageDetail {
  id: string;
  seq: number;
  body: string;
  edited_at: string;
}

export interface MessageEditedPayload {
  conversation_id: string;
  message: EditedMessageDetail;
  affected_reply_ids: string[];
  updated_preview: string | null;
}

export interface MessageDeletedPayload {
  conversation_id: string;
  message_id: string;
  seq: number;
  deleted_placeholder: string;
  affected_reply_ids: string[];
  updated_preview: string | null;
}

export type GroupUpdateAction =
  | "renamed"
  | "description_updated"
  | "member_added"
  | "member_removed"
  | "role_promoted"
  | "role_demoted"
  | "member_left";

export interface GroupSystemNotice {
  id: string;
  seq: number;
  text: string;
  created_at: string;
}

export interface GroupCreatedPayload {
  conversation: RealtimeConversationSummary;
  system_notice: RealtimeMessagePayload;
}

export interface GroupUpdatedPayload {
  conversation_id: string;
  action: GroupUpdateAction;
  group_name: string;
  group_description?: string | null;
  read_only_for_viewer: boolean;
  active_member_count?: number | null;
  viewer_role?: GroupRole | null;
  membership_status?: MembershipStatus | null;
  system_notice: RealtimeMessagePayload | GroupSystemNotice | null;
  effective_activity_at: string;
  affected_user_ids: string[];
}

export interface GroupSidebarRemovedPayload {
  conversation_id: string;
}

export interface GroupMembersAddedPayload {
  conversation: RealtimeConversationSummary;
  active_member_count: number;
  added_members: GroupMemberResponse[];
  system_notices: RealtimeMessagePayload[];
  effective_activity_at: string;
}

export interface PresenceUpdatedPayload {
  user_id: string;
  presence: PartnerPresencePayload | null;
}

export interface TypingUserPayload {
  user_id: string;
  display_name: string;
}

export interface TypingUpdatedPayload {
  conversation_id: string;
  typers: TypingUserPayload[];
}

export interface MessageReceiptUpdateItemPayload {
  message_id: string;
  seq: number;
  receipt_status: ReceiptStatusPayload;
}

export interface MessageReceiptUpdatedPayload {
  conversation_id: string;
  updates: MessageReceiptUpdateItemPayload[];
}

export type ConnectedEvent = EventEnvelope<"connected", ConnectedPayload>;
export type PongEvent = EventEnvelope<"pong", PongPayload>;
export type MessageCreatedEvent = EventEnvelope<"message_created", MessageCreatedPayload>;
export type ReadStateUpdatedEvent = EventEnvelope<"read_state_updated", ReadStateUpdatedPayload>;
export type DmHiddenEvent = EventEnvelope<"dm_hidden", DmHiddenPayload>;
export type DmUnhiddenEvent = EventEnvelope<"dm_unhidden", DmUnhiddenPayload>;
export type DmClearedEvent = EventEnvelope<"dm_cleared", DmClearedPayload>;
export type UserBlockedEvent = EventEnvelope<"user_blocked", UserBlockedPayload>;
export type UserUnblockedEvent = EventEnvelope<"user_unblocked", UserUnblockedPayload>;
export type MessageEditedEvent = EventEnvelope<"message_edited", MessageEditedPayload>;
export type MessageDeletedEvent = EventEnvelope<"message_deleted", MessageDeletedPayload>;
export type GroupCreatedEvent = EventEnvelope<"group_created", GroupCreatedPayload>;
export type GroupUpdatedEvent = EventEnvelope<"group_updated", GroupUpdatedPayload>;
export type GroupMembersAddedEvent = EventEnvelope<"group_members_added", GroupMembersAddedPayload>;
export type GroupSidebarRemovedEvent = EventEnvelope<"group_sidebar_removed", GroupSidebarRemovedPayload>;
export type PresenceUpdatedEvent = EventEnvelope<"presence_updated", PresenceUpdatedPayload>;
export type TypingUpdatedEvent = EventEnvelope<"typing_updated", TypingUpdatedPayload>;
export type MessageReceiptUpdatedEvent = EventEnvelope<
  "message_receipt_updated",
  MessageReceiptUpdatedPayload
>;

export type ActiveRealtimeServerEvent =
  | ConnectedEvent
  | PongEvent
  | MessageCreatedEvent
  | ReadStateUpdatedEvent
  | DmHiddenEvent
  | DmUnhiddenEvent
  | DmClearedEvent
  | UserBlockedEvent
  | UserUnblockedEvent
  | GroupCreatedEvent
  | GroupUpdatedEvent
  | GroupMembersAddedEvent
  | GroupSidebarRemovedEvent
  | PresenceUpdatedEvent
  | TypingUpdatedEvent
  | MessageReceiptUpdatedEvent;

export type SeamRealtimeServerEvent = MessageEditedEvent | MessageDeletedEvent;

export type RealtimeServerEvent = ActiveRealtimeServerEvent | SeamRealtimeServerEvent;
