import type { InfiniteData, QueryClient } from "@tanstack/react-query";
import {
  applyUserBlockedToCache,
  applyUserUnblockedToCache,
} from "@/features/blocking/api";
import {
  COMBINED_SEARCH_QUERY_KEY,
  CONVERSATIONS_QUERY_KEY,
  GROUP_DETAIL_QUERY_KEY,
  applyConversationClearedToCaches,
  purgeDepartedGroupCaches,
  removeConversationFromCaches,
} from "@/features/conversations/api";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
  GroupDetailResponse,
  GroupMemberResponse,
} from "@/features/conversations/types";
import { MESSAGE_SEARCH_QUERY_KEY, getMessagesQueryKey } from "@/features/messaging/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import type { MessageItemResponse, MessagePageResponse } from "@/features/messaging/types";
import { maxReceiptStatus } from "@/features/messaging/types";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import { usePresenceTypingStore } from "@/features/realtime/presence-typing-store";
import type {
  GroupCreatedEvent,
  GroupMembersAddedEvent,
  GroupSidebarRemovedEvent,
  GroupSystemNotice,
  GroupUpdatedEvent,
  MessageCreatedEvent,
  MessageDeletedEvent,
  MessageEditedEvent,
  MessageReceiptUpdatedEvent,
  PresenceUpdatedEvent,
  ReadStateUpdatedEvent,
  RealtimeConversationSummary,
  RealtimeMessagePayload,
  RealtimeServerEvent,
  TypingUpdatedEvent,
} from "@/features/realtime/types";
import { useAuthStore } from "@/lib/auth-store";

const KNOWN_EVENT_TYPES = new Set<string>([
  "connected",
  "pong",
  "message_created",
  "read_state_updated",
  "dm_hidden",
  "dm_unhidden",
  "dm_cleared",
  "user_blocked",
  "user_unblocked",
  "message_edited",
  "message_deleted",
  "group_created",
  "group_updated",
  "group_members_added",
  "group_sidebar_removed",
  "presence_updated",
  "typing_updated",
  "message_receipt_updated",
]);

type ExtendedConversationItem = ConversationSummaryResponse & {
  title?: string;
  effective_activity_at?: string;
  last_message_preview?: string | null;
  last_message_sender_id?: string | null;
  unread_count?: number;
  first_unread_seq?: number | null;
  last_read_seq?: number | null;
};

type CachedConversationList =
  | ConversationListResponse
  | InfiniteData<ConversationListResponse, string | undefined>;

export interface SeamMessageItem {
  id: string;
  seq: number;
  body: string;
  editedAt: string | null;
  isDeleted: boolean;
  quotedMessageId?: string | null;
  quotedPreview: string | null;
}

export interface SeamMessageFeedState {
  messages: SeamMessageItem[];
  sidebarPreview: string | null;
}

export interface SeamGroupState {
  title: string;
  readOnly: boolean;
  systemNotices: GroupSystemNotice[];
  effectiveActivityAt: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.length > 0;
}

function hasValidPayload(type: string, payload: unknown): boolean {
  if (!isRecord(payload)) {
    return false;
  }
  switch (type) {
    case "connected":
    case "pong":
      return true;
    case "message_created": {
      const conv = payload.conversation;
      const msg = payload.message;
      return (
        isRecord(conv) &&
        isNonEmptyString(conv.id) &&
        isRecord(msg) &&
        isNonEmptyString(msg.id) &&
        isNonEmptyString(msg.conversation_id)
      );
    }
    case "read_state_updated":
      return (
        isNonEmptyString(payload.conversation_id) &&
        typeof payload.unread_count === "number"
      );
    case "dm_hidden":
      return isNonEmptyString(payload.conversation_id);
    case "dm_unhidden": {
      const conv = payload.conversation;
      return isRecord(conv) && isNonEmptyString(conv.id);
    }
    case "dm_cleared":
      return (
        isNonEmptyString(payload.conversation_id) &&
        isNonEmptyString(payload.cleared_at) &&
        typeof payload.cleared_before_seq === "number" &&
        typeof payload.unread_count === "number"
      );
    case "user_blocked": {
      const blockedUser = payload.blocked_user;
      return (
        isRecord(blockedUser) &&
        isNonEmptyString(blockedUser.id) &&
        typeof blockedUser.display_name === "string" &&
        typeof blockedUser.username === "string" &&
        isNonEmptyString(blockedUser.blocked_at)
      );
    }
    case "user_unblocked":
      return isNonEmptyString(payload.unblocked_user_id);
    case "message_edited":
      return isNonEmptyString(payload.conversation_id) && isRecord(payload.message);
    case "message_deleted":
      return (
        isNonEmptyString(payload.conversation_id) &&
        isNonEmptyString(payload.message_id)
      );
    case "group_created": {
      const conv = payload.conversation;
      const notice = payload.system_notice;
      return isRecord(conv) && isNonEmptyString(conv.id) && isRecord(notice) && isNonEmptyString(notice.id);
    }
    case "group_updated":
      return isNonEmptyString(payload.conversation_id) && isNonEmptyString(payload.group_name);
    case "group_members_added": {
      const conv = payload.conversation;
      return (
        isRecord(conv) &&
        isNonEmptyString(conv.id) &&
        typeof payload.active_member_count === "number" &&
        Array.isArray(payload.added_members)
      );
    }
    case "group_sidebar_removed":
      return isNonEmptyString(payload.conversation_id);
    case "presence_updated":
      return (
        isNonEmptyString(payload.user_id) &&
        (payload.presence === null ||
          (isRecord(payload.presence) && typeof payload.presence.is_online === "boolean"))
      );
    case "typing_updated":
      return isNonEmptyString(payload.conversation_id) && Array.isArray(payload.typers);
    case "message_receipt_updated":
      return isNonEmptyString(payload.conversation_id) && Array.isArray(payload.updates);
    default:
      return false;
  }
}

export function parseRealtimeServerEvent(raw: string): RealtimeServerEvent | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(parsed)) {
    return null;
  }
  if (parsed.v !== 1 || typeof parsed.type !== "string") {
    return null;
  }
  if (!KNOWN_EVENT_TYPES.has(parsed.type)) {
    return null;
  }
  if (!hasValidPayload(parsed.type, parsed.payload)) {
    return null;
  }
  return parsed as unknown as RealtimeServerEvent;
}

function getEffectiveActivityMs(item: ExtendedConversationItem): number {
  const ts = item.effective_activity_at ?? item.last_message_at ?? item.created_at;
  const parsed = Date.parse(ts);
  return Number.isFinite(parsed) ? parsed : 0;
}

function sortByEffectiveActivity<T extends ExtendedConversationItem>(items: readonly T[]): T[] {
  return [...items].sort((a, b) => {
    const diff = getEffectiveActivityMs(b) - getEffectiveActivityMs(a);
    if (diff !== 0) {
      return diff;
    }
    return a.id.localeCompare(b.id);
  });
}

function isInfiniteData(value: CachedConversationList): value is InfiniteData<ConversationListResponse, string | undefined> {
  return "pages" in value && Array.isArray(value.pages);
}

function matchesFilter(
  filter: string | undefined,
  item: RealtimeConversationSummary,
): boolean {
  if (!filter || filter === "all") {
    return true;
  }
  if (filter === "dm") {
    return item.type === "dm";
  }
  if (filter === "groups") {
    return item.type === "group";
  }
  if (filter === "unread") {
    return item.unread_count > 0;
  }
  return true;
}

function toCachedSummary(conv: RealtimeConversationSummary): ExtendedConversationItem | null {
  if (conv.type === "dm" && !conv.partner) {
    return null;
  }
  return {
    id: conv.id,
    type: conv.type,
    partner: conv.type === "dm" ? conv.partner : null,
    created_at: conv.created_at,
    last_message_at: conv.last_message_at,
    title: conv.title,
    effective_activity_at: conv.effective_activity_at,
    last_message_preview: conv.last_message_preview,
    last_message_sender_id: conv.last_message_sender_id,
    last_message_sender_display_name: conv.last_message_sender_display_name ?? null,
    last_message_kind: conv.last_message_kind ?? null,
    unread_count: conv.unread_count,
    first_unread_seq: conv.first_unread_seq,
    last_read_seq: conv.last_read_seq,
    is_hidden: false,
    is_blocked_by_me: conv.is_blocked_by_me ?? false,
    last_message_is_deleted: conv.last_message_is_deleted ?? false,
    can_modify_messages: conv.can_modify_messages ?? true,
    group_description: conv.group_description ?? null,
    active_member_count: conv.active_member_count ?? null,
    viewer_role: conv.viewer_role ?? null,
    membership_status: conv.membership_status ?? null,
    ...(conv.partner_presence !== undefined ? { partner_presence: conv.partner_presence } : {}),
  };
}

function mergeSnapshotWithExistingPresence(
  existing: ExtendedConversationItem | undefined,
  incoming: ExtendedConversationItem,
  hasExplicitPresence: boolean,
): ExtendedConversationItem {
  if (hasExplicitPresence || !existing || existing.partner_presence === undefined) {
    return incoming;
  }
  return {
    ...incoming,
    partner_presence: existing.partner_presence,
  };
}

function upsertConversationSnapshotInCache(
  queryClient: QueryClient,
  incoming: RealtimeConversationSummary,
): void {
  const cachedItem = toCachedSummary(incoming);
  if (!cachedItem) {
    return;
  }
  const hasExplicitPresence = incoming.partner_presence !== undefined;

  const queries = queryClient.getQueriesData<CachedConversationList>({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });

  for (const [queryKey, data] of queries) {
    if (!data) {
      continue;
    }
    const keySecond = queryKey[1];
    if (keySecond === "detail") {
      if (queryKey[2] === incoming.id) {
        const existing = data as unknown as ExtendedConversationItem;
        queryClient.setQueryData(
          queryKey,
          mergeSnapshotWithExistingPresence(existing, cachedItem, hasExplicitPresence),
        );
      }
      continue;
    }
    const filter = typeof keySecond === "string" ? keySecond : undefined;
    const shouldInclude = matchesFilter(filter, incoming);

    if (isInfiniteData(data)) {
      let existingItem: ExtendedConversationItem | undefined;
      for (const page of data.pages) {
        const found = (page.items as ExtendedConversationItem[]).find(
          (item) => item.id === incoming.id,
        );
        if (found) {
          existingItem = found;
          break;
        }
      }
      const mergedItem = mergeSnapshotWithExistingPresence(
        existingItem,
        cachedItem,
        hasExplicitPresence,
      );
      const updatedPages = data.pages.map((page, pageIndex) => {
        const withoutTarget = (page.items as ExtendedConversationItem[]).filter(
          (item) => item.id !== incoming.id,
        );
        if (pageIndex === 0 && shouldInclude) {
          return {
            ...page,
            items: sortByEffectiveActivity([mergedItem, ...withoutTarget]),
          };
        }
        return {
          ...page,
          items: withoutTarget,
        };
      });
      queryClient.setQueryData(queryKey, {
        ...data,
        pages: updatedPages,
      });
    } else if ("items" in data && Array.isArray(data.items)) {
      const items = data.items as ExtendedConversationItem[];
      const existingItem = items.find((item) => item.id === incoming.id);
      const mergedItem = mergeSnapshotWithExistingPresence(
        existingItem,
        cachedItem,
        hasExplicitPresence,
      );
      const withoutTarget = items.filter((item) => item.id !== incoming.id);
      const nextItems = shouldInclude
        ? sortByEffectiveActivity([mergedItem, ...withoutTarget])
        : withoutTarget;
      queryClient.setQueryData(queryKey, {
        ...data,
        items: nextItems,
      });
    }
  }
}

function applyMessageCreatedToMessagesCache(
  queryClient: QueryClient,
  event: MessageCreatedEvent,
): void {
  const msg = event.payload.message;
  const key = getMessagesQueryKey(msg.conversation_id);
  const current = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
    key,
  );
  if (!current || current.pages.length === 0) {
    return;
  }

  const alreadyExists = current.pages.some((page) =>
    page.items.some((item) => item.id === msg.id),
  );
  if (alreadyExists) {
    return;
  }

  const newMessage: MessageItemResponse = {
    id: msg.id,
    seq: msg.seq,
    conversation_id: msg.conversation_id,
    kind: msg.kind ?? "user_message",
    system_notice_type: msg.system_notice_type ?? null,
    sender_id: msg.sender_id,
    sender_display_name: msg.sender_display_name,
    body: msg.body,
    created_at: msg.created_at,
    edited_at: msg.edited_at ?? null,
    is_deleted: msg.is_deleted ?? false,
    deleted_at: msg.deleted_at ?? null,
    quoted_message: msg.quoted_message ?? null,
    ...(msg.receipt_status !== undefined ? { receipt_status: msg.receipt_status } : {}),
  };

  const firstPage = current.pages[0]!;
  queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(key, {
    ...current,
    pages: [
      {
        ...firstPage,
        items: [...firstPage.items, newMessage],
      },
      ...current.pages.slice(1),
    ],
  });
}

function applyReadStateUpdated(
  queryClient: QueryClient,
  event: ReadStateUpdatedEvent,
): void {
  const { conversation_id, last_read_seq, unread_count, first_unread_seq } = event.payload;
  const queries = queryClient.getQueriesData<CachedConversationList>({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });

  for (const [queryKey, data] of queries) {
    if (!data) {
      continue;
    }
    const keySecond = queryKey[1];
    if (keySecond === "detail") {
      if (queryKey[2] === conversation_id) {
        queryClient.setQueryData(queryKey, {
          ...(data as unknown as ExtendedConversationItem),
          unread_count,
          first_unread_seq,
          last_read_seq,
        });
      }
      continue;
    }
    const isUnreadTab = keySecond === "unread";

    const updateItems = (items: readonly ExtendedConversationItem[]): ExtendedConversationItem[] => {
      const mapped = items.map((item) =>
        item.id === conversation_id
          ? {
              ...item,
              unread_count,
              first_unread_seq,
              last_read_seq,
            }
          : item,
      );
      if (isUnreadTab && unread_count === 0) {
        return mapped.filter((item) => item.id !== conversation_id);
      }
      return mapped;
    };

    if (isInfiniteData(data)) {
      queryClient.setQueryData(queryKey, {
        ...data,
        pages: data.pages.map((page) => ({
          ...page,
          items: updateItems(page.items as ExtendedConversationItem[]),
        })),
      });
    } else if ("items" in data && Array.isArray(data.items)) {
      queryClient.setQueryData(queryKey, {
        ...data,
        items: updateItems(data.items as ExtendedConversationItem[]),
      });
    }
  }
}

function formatMessageSnippet(body: string): string {
  const collapsed = body.replace(/\r\n|\r|\n/g, " ");
  return collapsed.length > 200 ? `${collapsed.slice(0, 200)}…` : collapsed;
}

function updateConversationPreviewInCaches(
  queryClient: QueryClient,
  conversationId: string,
  updatedPreview: string,
  isDeleted: boolean,
): void {
  const convQueries = queryClient.getQueriesData<CachedConversationList>({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });
  for (const [queryKey, data] of convQueries) {
    if (!data) {
      continue;
    }
    if (queryKey[1] === "detail") {
      if (queryKey[2] === conversationId) {
        queryClient.setQueryData(queryKey, {
          ...(data as unknown as ExtendedConversationItem),
          last_message_preview: updatedPreview,
          last_message_is_deleted: isDeleted,
        });
      }
      continue;
    }
    const updateItem = (item: ExtendedConversationItem): ExtendedConversationItem =>
      item.id === conversationId
        ? {
            ...item,
            last_message_preview: updatedPreview,
            last_message_is_deleted: isDeleted,
          }
        : item;
    if (isInfiniteData(data)) {
      queryClient.setQueryData(queryKey, {
        ...data,
        pages: data.pages.map((page) => ({
          ...page,
          items: (page.items as ExtendedConversationItem[]).map(updateItem),
        })),
      });
    } else if ("items" in data && Array.isArray(data.items)) {
      queryClient.setQueryData(queryKey, {
        ...data,
        items: (data.items as ExtendedConversationItem[]).map(updateItem),
      });
    }
  }
}

function applyMessageEditedToCaches(
  queryClient: QueryClient,
  event: MessageEditedEvent,
): void {
  const { conversation_id, message, affected_reply_ids, updated_preview } = event.payload;
  const affectedReplies = new Set(affected_reply_ids);
  const snippet = formatMessageSnippet(message.body);

  const messagesKey = getMessagesQueryKey(conversation_id);
  const currentMessages = queryClient.getQueryData<
    InfiniteData<MessagePageResponse, string | undefined>
  >(messagesKey);
  if (currentMessages) {
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(messagesKey, {
      ...currentMessages,
      pages: currentMessages.pages.map((page) => ({
        ...page,
        items: page.items.map((item) => {
          if (item.id === message.id) {
            return {
              ...item,
              body: message.body,
              edited_at: message.edited_at,
            };
          }
          if (
            item.quoted_message &&
            (item.quoted_message.id === message.id || affectedReplies.has(item.id)) &&
            !item.quoted_message.is_deleted &&
            item.quoted_message.is_visible_to_viewer
          ) {
            return {
              ...item,
              quoted_message: {
                ...item.quoted_message,
                body_snippet: snippet,
              },
            };
          }
          return item;
        }),
      })),
    });
  }

  useDraftStore.getState().updateReplyTargetSnippet(conversation_id, message.id, snippet);

  if (updated_preview !== null) {
    updateConversationPreviewInCaches(queryClient, conversation_id, updated_preview, false);
  }

  void queryClient.invalidateQueries({
    queryKey: [...MESSAGE_SEARCH_QUERY_KEY, conversation_id],
  });
}

function applyMessageDeletedToCaches(
  queryClient: QueryClient,
  event: MessageDeletedEvent,
): void {
  const { conversation_id, message_id, deleted_placeholder, affected_reply_ids, updated_preview } =
    event.payload;
  const affectedReplies = new Set(affected_reply_ids);
  const placeholder = deleted_placeholder || "This message was deleted";

  const messagesKey = getMessagesQueryKey(conversation_id);
  const currentMessages = queryClient.getQueryData<
    InfiniteData<MessagePageResponse, string | undefined>
  >(messagesKey);
  if (currentMessages) {
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(messagesKey, {
      ...currentMessages,
      pages: currentMessages.pages.map((page) => ({
        ...page,
        items: page.items.map((item) => {
          if (item.id === message_id) {
            return {
              ...item,
              body: placeholder,
              is_deleted: true,
              deleted_at: event.occurred_at,
              edited_at: null,
              receipt_status: null,
            };
          }
          if (
            item.quoted_message &&
            (item.quoted_message.id === message_id || affectedReplies.has(item.id))
          ) {
            return {
              ...item,
              quoted_message: {
                ...item.quoted_message,
                is_deleted: true,
                body_snippet: null,
              },
            };
          }
          return item;
        }),
      })),
    });
  }

  const draftStore = useDraftStore.getState();
  if (draftStore.replyTargets[conversation_id]?.messageId === message_id) {
    draftStore.clearReplyTarget(conversation_id);
  }

  if (updated_preview !== null) {
    updateConversationPreviewInCaches(queryClient, conversation_id, updated_preview, true);
  }

  void queryClient.invalidateQueries({
    queryKey: [...MESSAGE_SEARCH_QUERY_KEY, conversation_id],
  });
  useRealtimeControlStore.getState().notifyMessageDetailsDeleted(conversation_id, message_id);
}

function applyPresenceUpdatedToCaches(
  queryClient: QueryClient,
  event: PresenceUpdatedEvent,
): void {
  const { user_id, presence } = event.payload;
  usePresenceTypingStore.getState().setPresence(
    user_id,
    presence
      ? {
          isOnline: presence.is_online,
          lastSeenAt: presence.last_seen_at,
        }
      : null,
  );

  const queries = queryClient.getQueriesData<CachedConversationList>({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });
  for (const [queryKey, data] of queries) {
    if (!data) {
      continue;
    }
    if (queryKey[1] === "detail") {
      const item = data as unknown as ExtendedConversationItem;
      if (item.type === "dm" && item.partner?.id === user_id) {
        queryClient.setQueryData(queryKey, {
          ...item,
          partner_presence: presence,
        });
      }
      continue;
    }
    const updateItem = (item: ExtendedConversationItem): ExtendedConversationItem =>
      item.type === "dm" && item.partner?.id === user_id
        ? { ...item, partner_presence: presence }
        : item;
    if (isInfiniteData(data)) {
      queryClient.setQueryData(queryKey, {
        ...data,
        pages: data.pages.map((page) => ({
          ...page,
          items: (page.items as ExtendedConversationItem[]).map(updateItem),
        })),
      });
    } else if ("items" in data && Array.isArray(data.items)) {
      queryClient.setQueryData(queryKey, {
        ...data,
        items: (data.items as ExtendedConversationItem[]).map(updateItem),
      });
    }
  }
}

function applyTypingUpdatedToStore(event: TypingUpdatedEvent): void {
  const currentUserId = useAuthStore.getState().user?.id;
  const filtered = event.payload.typers
    .filter((typer) => typer.user_id !== currentUserId)
    .map((typer) => ({
      userId: typer.user_id,
      displayName: typer.display_name,
    }));
  usePresenceTypingStore.getState().setTypers(event.payload.conversation_id, filtered);
}

function applyMessageReceiptUpdatedToCaches(
  queryClient: QueryClient,
  event: MessageReceiptUpdatedEvent,
): void {
  const { conversation_id, updates } = event.payload;
  if (updates.length === 0) {
    return;
  }
  const updateMap = new Map(updates.map((item) => [item.message_id, item.receipt_status]));
  const messagesKey = getMessagesQueryKey(conversation_id);
  const currentMessages = queryClient.getQueryData<
    InfiniteData<MessagePageResponse, string | undefined>
  >(messagesKey);

  if (currentMessages) {
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(messagesKey, {
      ...currentMessages,
      pages: currentMessages.pages.map((page) => ({
        ...page,
        items: page.items.map((item) => {
          const candidate = updateMap.get(item.id);
          if (!candidate || item.is_deleted || item.kind === "system_notice") {
            return item;
          }
          return {
            ...item,
            receipt_status: maxReceiptStatus(item.receipt_status, candidate),
          };
        }),
      })),
    });
  }

  for (const update of updates) {
    void queryClient.invalidateQueries({
      queryKey: ["message-details", conversation_id, update.message_id],
    });
  }
}

function sortGroupMembers(members: readonly GroupMemberResponse[]): GroupMemberResponse[] {
  return [...members].sort((a, b) => {
    const roleDiff = (a.role === "admin" ? 0 : 1) - (b.role === "admin" ? 0 : 1);
    if (roleDiff !== 0) {
      return roleDiff;
    }
    const nameDiff = a.display_name.toLowerCase().localeCompare(b.display_name.toLowerCase());
    if (nameDiff !== 0) {
      return nameDiff;
    }
    const userDiff = a.username.toLowerCase().localeCompare(b.username.toLowerCase());
    if (userDiff !== 0) {
      return userDiff;
    }
    return a.id.localeCompare(b.id);
  });
}

function isLegacyGroupSystemNotice(
  notice: RealtimeMessagePayload | GroupSystemNotice,
): notice is GroupSystemNotice {
  return "text" in notice && !("body" in notice);
}

function toMessageItemFromNotice(
  conversationId: string,
  notice: RealtimeMessagePayload | GroupSystemNotice,
): MessageItemResponse {
  if (isLegacyGroupSystemNotice(notice)) {
    return {
      id: notice.id,
      seq: notice.seq,
      conversation_id: conversationId,
      kind: "system_notice",
      system_notice_type: "group_renamed",
      sender_id: "",
      sender_display_name: "",
      body: notice.text,
      created_at: notice.created_at,
      edited_at: null,
      is_deleted: false,
      deleted_at: null,
      quoted_message: null,
    };
  }
  return {
    id: notice.id,
    seq: notice.seq,
    conversation_id: notice.conversation_id,
    kind: notice.kind ?? "system_notice",
    system_notice_type: notice.system_notice_type ?? null,
    sender_id: notice.sender_id,
    sender_display_name: notice.sender_display_name,
    body: notice.body,
    created_at: notice.created_at,
    edited_at: null,
    is_deleted: false,
    deleted_at: null,
    quoted_message: null,
  };
}

function appendMessagesToCache(
  queryClient: QueryClient,
  conversationId: string,
  incoming: readonly MessageItemResponse[],
): void {
  if (incoming.length === 0) {
    return;
  }
  const key = getMessagesQueryKey(conversationId);
  const current = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
    key,
  );
  if (!current || current.pages.length === 0) {
    return;
  }
  const existingIds = new Set(
    current.pages.flatMap((page) => page.items.map((item) => item.id)),
  );
  const toAppend = incoming.filter((item) => !existingIds.has(item.id));
  if (toAppend.length === 0) {
    return;
  }
  const firstPage = current.pages[0]!;
  queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(key, {
    ...current,
    pages: [
      {
        ...firstPage,
        items: [...firstPage.items, ...toAppend],
      },
      ...current.pages.slice(1),
    ],
  });
}

function applyGroupCreatedToCaches(
  queryClient: QueryClient,
  event: GroupCreatedEvent,
): void {
  upsertConversationSnapshotInCache(queryClient, event.payload.conversation);
  appendMessagesToCache(queryClient, event.payload.conversation.id, [
    toMessageItemFromNotice(event.payload.conversation.id, event.payload.system_notice),
  ]);
}

function applyGroupUpdatedToCaches(
  queryClient: QueryClient,
  event: GroupUpdatedEvent,
): void {
  const {
    conversation_id,
    action,
    group_name,
    group_description,
    read_only_for_viewer,
    active_member_count,
    viewer_role,
    membership_status,
    system_notice,
    effective_activity_at,
  } = event.payload;
  const hasDescription = group_description !== undefined;
  const hasActiveMemberCount = active_member_count !== undefined;
  const hasViewerRole = viewer_role !== undefined;
  const hasMembershipStatus = membership_status !== undefined;
  const noticeText = system_notice
    ? isLegacyGroupSystemNotice(system_notice)
      ? system_notice.text
      : system_notice.body
    : null;

  const queries = queryClient.getQueriesData<CachedConversationList>({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });
  for (const [queryKey, data] of queries) {
    if (!data) {
      continue;
    }
    const updateItem = (item: ExtendedConversationItem): ExtendedConversationItem => {
      if (item.id !== conversation_id) {
        return item;
      }
      return {
        ...item,
        title: group_name,
        ...(hasDescription ? { group_description } : {}),
        ...(read_only_for_viewer
          ? {
              can_modify_messages: false,
              active_member_count: null,
              viewer_role: null,
              membership_status:
                membership_status ?? (action === "member_removed" ? "removed" : "left"),
            }
          : {
              ...(hasActiveMemberCount ? { active_member_count } : {}),
              ...(hasViewerRole ? { viewer_role } : {}),
              ...(hasMembershipStatus ? { membership_status } : {}),
            }),
        ...(system_notice
          ? {
              last_message_preview: noticeText,
              last_message_kind: "system_notice" as const,
              last_message_is_deleted: false,
              last_message_at: system_notice.created_at,
              effective_activity_at,
            }
          : {}),
      };
    };

    if (queryKey[1] === "detail") {
      if (queryKey[2] === conversation_id) {
        queryClient.setQueryData(
          queryKey,
          updateItem(data as unknown as ExtendedConversationItem),
        );
      }
      continue;
    }
    if (isInfiniteData(data)) {
      queryClient.setQueryData(queryKey, {
        ...data,
        pages: data.pages.map((page, index) => {
          const mapped = (page.items as ExtendedConversationItem[]).map(updateItem);
          return {
            ...page,
            items: index === 0 && system_notice ? sortByEffectiveActivity(mapped) : mapped,
          };
        }),
      });
    } else if ("items" in data && Array.isArray(data.items)) {
      const mapped = (data.items as ExtendedConversationItem[]).map(updateItem);
      queryClient.setQueryData(queryKey, {
        ...data,
        items: system_notice ? sortByEffectiveActivity(mapped) : mapped,
      });
    }
  }

  const detailKey = [...GROUP_DETAIL_QUERY_KEY, conversation_id] as const;
  if (read_only_for_viewer) {
    useDraftStore.getState().clearDraft(conversation_id);
    useDraftStore.getState().clearReplyTarget(conversation_id);
    usePresenceTypingStore.getState().clearTypingForConversation(conversation_id);
    queryClient.removeQueries({ queryKey: detailKey, exact: true });
    useRealtimeControlStore.getState().notifyGroupDrawerClose(conversation_id);
    useRealtimeControlStore.getState().notifyMessageDetailsClose(conversation_id);
  } else {
    const currentDetail = queryClient.getQueryData<GroupDetailResponse>(detailKey);
    if (currentDetail) {
      queryClient.setQueryData<GroupDetailResponse>(detailKey, {
        ...currentDetail,
        name: group_name,
        ...(hasDescription ? { description: group_description } : {}),
        ...(hasActiveMemberCount && active_member_count !== null ? { active_member_count } : {}),
        ...(hasViewerRole && viewer_role !== null ? { viewer_role } : {}),
      });
    }
    if (
      action === "member_removed" ||
      action === "member_left" ||
      action === "role_promoted" ||
      action === "role_demoted"
    ) {
      void queryClient.invalidateQueries({ queryKey: detailKey });
    }
    if (action === "member_removed" || action === "member_left") {
      void queryClient.invalidateQueries({ queryKey: ["message-details", conversation_id] });
    }
  }

  if (system_notice) {
    appendMessagesToCache(queryClient, conversation_id, [
      toMessageItemFromNotice(conversation_id, system_notice),
    ]);
  }
  if (action === "renamed") {
    void queryClient.invalidateQueries({ queryKey: COMBINED_SEARCH_QUERY_KEY });
  }
}

function applyGroupSidebarRemovedToCaches(
  queryClient: QueryClient,
  event: GroupSidebarRemovedEvent,
): void {
  purgeDepartedGroupCaches(queryClient, event.payload.conversation_id);
}

function hasDepartedCachedState(queryClient: QueryClient, conversationId: string): boolean {
  const detail = queryClient.getQueryData<ConversationSummaryResponse>([
    ...CONVERSATIONS_QUERY_KEY,
    "detail",
    conversationId,
  ]);
  if (detail && (detail.membership_status === "left" || detail.membership_status === "removed")) {
    return true;
  }
  const queries = queryClient.getQueriesData<CachedConversationList>({
    queryKey: CONVERSATIONS_QUERY_KEY,
  });
  for (const [queryKey, data] of queries) {
    if (!data || queryKey[1] === "detail") {
      continue;
    }
    const items: ExtendedConversationItem[] = isInfiniteData(data)
      ? data.pages.flatMap((page) => page.items as ExtendedConversationItem[])
      : "items" in data && Array.isArray(data.items)
        ? (data.items as ExtendedConversationItem[])
        : [];
    const found = items.find((item) => item.id === conversationId);
    if (found && (found.membership_status === "left" || found.membership_status === "removed")) {
      return true;
    }
  }
  return false;
}

function applyGroupMembersAddedToCaches(
  queryClient: QueryClient,
  event: GroupMembersAddedEvent,
): void {
  const { conversation, active_member_count, added_members, system_notices } = event.payload;
  const wasDeparted = hasDepartedCachedState(queryClient, conversation.id);
  upsertConversationSnapshotInCache(queryClient, conversation);
  appendMessagesToCache(
    queryClient,
    conversation.id,
    system_notices.map((notice) => toMessageItemFromNotice(conversation.id, notice)),
  );

  if (wasDeparted && conversation.membership_status === "active") {
    void queryClient.invalidateQueries({ queryKey: getMessagesQueryKey(conversation.id) });
    void queryClient.invalidateQueries({
      queryKey: [...MESSAGE_SEARCH_QUERY_KEY, conversation.id],
    });
  }

  const detailKey = [...GROUP_DETAIL_QUERY_KEY, conversation.id] as const;
  const currentDetail = queryClient.getQueryData<GroupDetailResponse>(detailKey);
  if (currentDetail) {
    const byId = new Map<string, GroupMemberResponse>();
    for (const member of currentDetail.members) {
      byId.set(member.id, member);
    }
    for (const member of added_members) {
      byId.set(member.id, member);
    }
    queryClient.setQueryData<GroupDetailResponse>(detailKey, {
      ...currentDetail,
      active_member_count,
      members: sortGroupMembers(Array.from(byId.values())),
    });
  }
}

export function applyRealtimeServerEvent(
  queryClient: QueryClient,
  event: RealtimeServerEvent,
): void {
  switch (event.type) {
    case "message_created":
      usePresenceTypingStore
        .getState()
        .removeTyper(event.payload.conversation.id, event.payload.message.sender_id);
      upsertConversationSnapshotInCache(queryClient, event.payload.conversation);
      applyMessageCreatedToMessagesCache(queryClient, event);
      void queryClient.invalidateQueries({
        queryKey: [...MESSAGE_SEARCH_QUERY_KEY, event.payload.message.conversation_id],
      });
      return;
    case "message_edited":
      applyMessageEditedToCaches(queryClient, event);
      return;
    case "message_deleted":
      applyMessageDeletedToCaches(queryClient, event);
      return;
    case "read_state_updated":
      applyReadStateUpdated(queryClient, event);
      return;
    case "dm_hidden":
      removeConversationFromCaches(queryClient, event.payload.conversation_id);
      return;
    case "dm_unhidden":
      upsertConversationSnapshotInCache(queryClient, event.payload.conversation);
      return;
    case "dm_cleared":
      applyConversationClearedToCaches(queryClient, event.payload);
      return;
    case "user_blocked":
      applyUserBlockedToCache(queryClient, event.payload.blocked_user);
      return;
    case "user_unblocked":
      applyUserUnblockedToCache(queryClient, event.payload.unblocked_user_id);
      return;
    case "group_created":
      applyGroupCreatedToCaches(queryClient, event);
      return;
    case "group_updated":
      applyGroupUpdatedToCaches(queryClient, event);
      return;
    case "group_members_added":
      applyGroupMembersAddedToCaches(queryClient, event);
      return;
    case "group_sidebar_removed":
      applyGroupSidebarRemovedToCaches(queryClient, event);
      return;
    case "presence_updated":
      applyPresenceUpdatedToCaches(queryClient, event);
      return;
    case "typing_updated":
      applyTypingUpdatedToStore(event);
      return;
    case "message_receipt_updated":
      applyMessageReceiptUpdatedToCaches(queryClient, event);
      return;
    case "connected":
    case "pong":
      return;
  }
}

export function applyMessageEditedSeam(
  state: SeamMessageFeedState,
  event: MessageEditedEvent,
): SeamMessageFeedState {
  const { message, affected_reply_ids, updated_preview } = event.payload;
  const affectedReplies = new Set(affected_reply_ids);

  return {
    messages: state.messages.map((item) => {
      if (item.id === message.id) {
        return {
          ...item,
          body: message.body,
          editedAt: message.edited_at,
        };
      }
      if (affectedReplies.has(item.id)) {
        return {
          ...item,
          quotedPreview: message.body,
        };
      }
      return item;
    }),
    sidebarPreview: updated_preview !== null ? updated_preview : state.sidebarPreview,
  };
}

export function applyMessageDeletedSeam(
  state: SeamMessageFeedState,
  event: MessageDeletedEvent,
): SeamMessageFeedState {
  const { message_id, deleted_placeholder, affected_reply_ids, updated_preview } = event.payload;
  const affectedReplies = new Set(affected_reply_ids);

  return {
    messages: state.messages.map((item) => {
      if (item.id === message_id) {
        return {
          ...item,
          body: deleted_placeholder,
          isDeleted: true,
        };
      }
      if (affectedReplies.has(item.id)) {
        return {
          ...item,
          quotedPreview: deleted_placeholder,
        };
      }
      return item;
    }),
    sidebarPreview: updated_preview !== null ? updated_preview : state.sidebarPreview,
  };
}

export function applyGroupUpdatedSeam(
  state: SeamGroupState,
  event: GroupUpdatedEvent,
): SeamGroupState {
  const { group_name, read_only_for_viewer, system_notice, effective_activity_at } = event.payload;
  const normalizedNotice: GroupSystemNotice | null = system_notice
    ? isLegacyGroupSystemNotice(system_notice)
      ? system_notice
      : {
          id: system_notice.id,
          seq: system_notice.seq,
          text: system_notice.body,
          created_at: system_notice.created_at,
        }
    : null;
  const nextNotices =
    normalizedNotice && !state.systemNotices.some((notice) => notice.id === normalizedNotice.id)
      ? [...state.systemNotices, normalizedNotice]
      : state.systemNotices;

  return {
    title: group_name,
    readOnly: read_only_for_viewer,
    systemNotices: nextNotices,
    effectiveActivityAt: effective_activity_at,
  };
}
