export type ConversationKind = "dm" | "group";

export interface MessageItemResponse {
  readonly id: string;
  readonly seq: number;
  readonly conversation_id: string;
  readonly sender_id: string;
  readonly sender_display_name: string;
  readonly body: string;
  readonly created_at: string;
}

export interface MessagePageResponse {
  readonly items: readonly MessageItemResponse[];
  readonly has_more: boolean;
  readonly next_cursor: string | null;
}

export interface UserMessageFeedItem {
  readonly kind: "user_message";
  readonly id: string;
  readonly seq: number;
  readonly senderId: string;
  readonly senderDisplayName: string;
  readonly body: string;
  readonly createdAt: string;
}

export interface SystemNoticeFeedItem {
  readonly kind: "system_notice";
  readonly id: string;
  readonly seq: number;
  readonly text: string;
  readonly createdAt: string;
}

export type FeedItem = UserMessageFeedItem | SystemNoticeFeedItem;

export function toUserMessageFeedItem(dto: MessageItemResponse): UserMessageFeedItem {
  return {
    kind: "user_message",
    id: dto.id,
    seq: dto.seq,
    senderId: dto.sender_id,
    senderDisplayName: dto.sender_display_name,
    body: dto.body,
    createdAt: dto.created_at,
  };
}
