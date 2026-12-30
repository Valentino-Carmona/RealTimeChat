export type ConversationKind = "dm" | "group";

export type ReceiptStatus = "sent" | "delivered" | "read";

export const RECEIPT_STATUS_RANK: Readonly<Record<ReceiptStatus, number>> = {
  sent: 0,
  delivered: 1,
  read: 2,
};

export function maxReceiptStatus(
  current: ReceiptStatus | null | undefined,
  candidate: ReceiptStatus,
): ReceiptStatus {
  if (!current) {
    return candidate;
  }
  return RECEIPT_STATUS_RANK[candidate] > RECEIPT_STATUS_RANK[current] ? candidate : current;
}

export interface MessageReaderEntry {
  readonly user_id: string;
  readonly display_name: string;
  readonly username: string;
  readonly read_at: string;
}

export interface MessageUnreadMemberEntry {
  readonly user_id: string;
  readonly display_name: string;
  readonly username: string;
}

export interface MessageDetailsResponse {
  readonly message_id: string;
  readonly conversation_id: string;
  readonly receipt_status: ReceiptStatus;
  readonly read_by: readonly MessageReaderEntry[];
  readonly unread_by: readonly MessageUnreadMemberEntry[];
}

export interface QuotedMessageResponse {
  readonly id: string;
  readonly seq: number;
  readonly sender_id: string | null;
  readonly sender_display_name: string | null;
  readonly body_snippet: string | null;
  readonly is_deleted: boolean | null;
  readonly is_visible_to_viewer: boolean;
}

export interface QuotedMessageFeedItem {
  readonly id: string;
  readonly seq: number;
  readonly senderId: string | null;
  readonly senderDisplayName: string | null;
  readonly bodySnippet: string | null;
  readonly isDeleted: boolean | null;
  readonly isVisibleToViewer: boolean;
}

export interface DeleteMessageResponse {
  readonly id: string;
  readonly seq: number;
  readonly conversation_id: string;
  readonly body: string;
  readonly is_deleted: boolean;
  readonly deleted_at: string;
}

export interface MessageSearchMatchResponse {
  readonly id: string;
  readonly seq: number;
  readonly created_at: string;
}

export interface MessageSearchResponse {
  readonly query: string;
  readonly total_matches: number;
  readonly matches: readonly MessageSearchMatchResponse[];
  readonly truncated: boolean;
}

export interface MessageItemResponse {
  readonly id: string;
  readonly seq: number;
  readonly conversation_id: string;
  readonly kind?: "user_message" | "system_notice";
  readonly system_notice_type?: string | null;
  readonly sender_id: string;
  readonly sender_display_name: string;
  readonly body: string;
  readonly created_at: string;
  readonly edited_at?: string | null;
  readonly is_deleted?: boolean;
  readonly deleted_at?: string | null;
  readonly quoted_message?: QuotedMessageResponse | null;
  readonly receipt_status?: ReceiptStatus | null;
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
  readonly editedAt?: string | null;
  readonly isDeleted?: boolean;
  readonly deletedAt?: string | null;
  readonly quotedMessage?: QuotedMessageFeedItem | null;
  readonly receiptStatus?: ReceiptStatus | null;
}

export interface SystemNoticeFeedItem {
  readonly kind: "system_notice";
  readonly id: string;
  readonly seq: number;
  readonly text: string;
  readonly createdAt: string;
}

export type FeedItem = UserMessageFeedItem | SystemNoticeFeedItem;

export function toQuotedMessageFeedItem(
  dto: QuotedMessageResponse | null | undefined,
): QuotedMessageFeedItem | null {
  if (!dto) {
    return null;
  }
  return {
    id: dto.id,
    seq: dto.seq,
    senderId: dto.sender_id,
    senderDisplayName: dto.sender_display_name,
    bodySnippet: dto.body_snippet,
    isDeleted: dto.is_deleted,
    isVisibleToViewer: dto.is_visible_to_viewer,
  };
}

export function toUserMessageFeedItem(dto: MessageItemResponse): UserMessageFeedItem {
  return {
    kind: "user_message",
    id: dto.id,
    seq: dto.seq,
    senderId: dto.sender_id,
    senderDisplayName: dto.sender_display_name,
    body: dto.body,
    createdAt: dto.created_at,
    editedAt: dto.edited_at ?? null,
    isDeleted: dto.is_deleted ?? false,
    deletedAt: dto.deleted_at ?? null,
    quotedMessage: toQuotedMessageFeedItem(dto.quoted_message),
    receiptStatus: dto.is_deleted ? null : (dto.receipt_status ?? null),
  };
}

export function toFeedItem(dto: MessageItemResponse): FeedItem {
  if (dto.kind === "system_notice") {
    return {
      kind: "system_notice",
      id: dto.id,
      seq: dto.seq,
      text: dto.body,
      createdAt: dto.created_at,
    };
  }
  return toUserMessageFeedItem(dto);
}
