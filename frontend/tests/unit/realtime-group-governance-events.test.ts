import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  CONVERSATIONS_QUERY_KEY,
  GROUP_DETAIL_QUERY_KEY,
} from "@/features/conversations/api";
import type {
  ConversationListResponse,
  ConversationSummaryResponse,
  GroupDetailResponse,
} from "@/features/conversations/types";
import { MESSAGE_SEARCH_QUERY_KEY, getMessagesQueryKey } from "@/features/messaging/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import {
  applyRealtimeServerEvent,
  parseRealtimeServerEvent,
} from "@/features/realtime/event-handlers";

const GROUP_ID = "11111111-1111-1111-1111-111111111111";
const ACTOR_ID = "22222222-2222-2222-2222-222222222222";
const NOW = "2026-12-29T12:15:00Z";

function makeActiveGroupSummary(): ConversationSummaryResponse {
  return {
    id: GROUP_ID,
    type: "group",
    title: "Engineering",
    partner: null,
    created_at: "2026-12-29T10:00:00Z",
    last_message_at: "2026-12-29T12:00:00Z",
    effective_activity_at: "2026-12-29T12:00:00Z",
    last_message_preview: "Hello team",
    last_message_sender_id: ACTOR_ID,
    last_message_sender_display_name: "Elena",
    last_message_kind: "user_message",
    unread_count: 3,
    first_unread_seq: 10,
    last_read_seq: 9,
    is_hidden: false,
    is_blocked_by_me: false,
    last_message_is_deleted: false,
    can_modify_messages: true,
    group_description: "Core eng",
    active_member_count: 3,
    viewer_role: "member",
    membership_status: "active",
  };
}

function makeGroupDetail(): GroupDetailResponse {
  return {
    id: GROUP_ID,
    name: "Engineering",
    description: "Core eng",
    created_at: "2026-12-29T10:00:00Z",
    active_member_count: 3,
    max_members: 100,
    viewer_role: "member",
    members: [],
  };
}

describe("realtime group governance events", () => {
  beforeEach(() => {
    useDraftStore.getState().clearAllDrafts();
    useRealtimeControlStore.getState().reset();
  });

  it("handles group_updated read_only_for_viewer=true preserving unread_count and clearing draft/reply/drawer", () => {
    const queryClient = new QueryClient();
    const conv = makeActiveGroupSummary();
    queryClient.setQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [conv],
    });
    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "detail", GROUP_ID], conv);
    queryClient.setQueryData([...GROUP_DETAIL_QUERY_KEY, GROUP_ID], makeGroupDetail());
    queryClient.setQueryData(getMessagesQueryKey(GROUP_ID), {
      pages: [{ items: [], has_more: false, next_cursor: null }],
      pageParams: [undefined],
    });

    useDraftStore.getState().setDraft(GROUP_ID, "unsent draft");
    useDraftStore.getState().setReplyTarget(GROUP_ID, {
      messageId: "m1",
      seq: 1,
      senderId: ACTOR_ID,
      senderDisplayName: "Elena",
      bodySnippet: "hi",
    });

    const closeDrawerSpy = vi.fn();
    useRealtimeControlStore.getState().registerGroupDrawerCloseHandler(closeDrawerSpy);

    const parsed = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "group_updated",
        event_id: "evt-1",
        occurred_at: NOW,
        payload: {
          conversation_id: GROUP_ID,
          action: "member_removed",
          group_name: "Engineering",
          read_only_for_viewer: true,
          active_member_count: null,
          viewer_role: null,
          membership_status: "removed",
          system_notice: {
            id: "n-1",
            seq: 20,
            conversation_id: GROUP_ID,
            kind: "system_notice",
            system_notice_type: "member_removed",
            sender_id: ACTOR_ID,
            sender_display_name: "Elena",
            body: "Elena removed Marco",
            created_at: NOW,
          },
          effective_activity_at: NOW,
          affected_user_ids: ["33333333-3333-3333-3333-333333333333"],
        },
      }),
    );
    expect(parsed).not.toBeNull();
    applyRealtimeServerEvent(queryClient, parsed!);

    const updatedList = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    const updatedItem = updatedList?.items[0];
    expect(updatedItem?.membership_status).toBe("removed");
    expect(updatedItem?.can_modify_messages).toBe(false);
    expect(updatedItem?.active_member_count).toBeNull();
    expect(updatedItem?.viewer_role).toBeNull();
    expect(updatedItem?.unread_count).toBe(3);
    expect(updatedItem?.last_message_preview).toBe("Elena removed Marco");

    // Draft & reply target cleared
    expect(useDraftStore.getState().drafts[GROUP_ID] ?? "").toBe("");
    expect(useDraftStore.getState().replyTargets[GROUP_ID]).toBeUndefined();

    // Group detail removed & drawer close signaled
    expect(queryClient.getQueryData([...GROUP_DETAIL_QUERY_KEY, GROUP_ID])).toBeUndefined();
    expect(closeDrawerSpy).toHaveBeenCalledWith(GROUP_ID);
  });

  it("handles group_updated role_promoted for active members updating viewer_role and count", () => {
    const queryClient = new QueryClient();
    const conv = makeActiveGroupSummary();
    queryClient.setQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [conv],
    });
    queryClient.setQueryData([...GROUP_DETAIL_QUERY_KEY, GROUP_ID], makeGroupDetail());
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const parsed = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "group_updated",
        event_id: "evt-2",
        occurred_at: NOW,
        payload: {
          conversation_id: GROUP_ID,
          action: "role_promoted",
          group_name: "Engineering",
          read_only_for_viewer: false,
          active_member_count: 2,
          viewer_role: "admin",
          membership_status: "active",
          system_notice: {
            id: "n-2",
            seq: 21,
            conversation_id: GROUP_ID,
            kind: "system_notice",
            system_notice_type: "member_promoted",
            sender_id: ACTOR_ID,
            sender_display_name: "Elena",
            body: "Elena promoted Marco to Admin",
            created_at: NOW,
          },
          effective_activity_at: NOW,
          affected_user_ids: ["33333333-3333-3333-3333-333333333333"],
        },
      }),
    );
    expect(parsed).not.toBeNull();
    applyRealtimeServerEvent(queryClient, parsed!);

    const updatedItem = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ])?.items[0];
    expect(updatedItem?.active_member_count).toBe(2);
    expect(updatedItem?.viewer_role).toBe("admin");
    expect(updatedItem?.membership_status).toBe("active");
    expect(updatedItem?.unread_count).toBe(3);
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: [...GROUP_DETAIL_QUERY_KEY, GROUP_ID],
    });
  });

  it("handles group_sidebar_removed removing caches and notifying hidden handler", () => {
    const queryClient = new QueryClient();
    const conv = { ...makeActiveGroupSummary(), membership_status: "left" as const };
    queryClient.setQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [conv],
    });
    queryClient.setQueryData([...CONVERSATIONS_QUERY_KEY, "detail", GROUP_ID], conv);
    queryClient.setQueryData(getMessagesQueryKey(GROUP_ID), {
      pages: [{ items: [], has_more: false, next_cursor: null }],
      pageParams: [undefined],
    });
    queryClient.setQueryData([...MESSAGE_SEARCH_QUERY_KEY, GROUP_ID], { matches: [] });

    const hiddenSpy = vi.fn();
    useRealtimeControlStore.getState().registerHiddenHandler(hiddenSpy);
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const parsed = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "group_sidebar_removed",
        event_id: "evt-3",
        occurred_at: NOW,
        payload: { conversation_id: GROUP_ID },
      }),
    );
    expect(parsed).not.toBeNull();
    applyRealtimeServerEvent(queryClient, parsed!);

    expect(
      queryClient.getQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"])
        ?.items,
    ).toEqual([]);
    expect(queryClient.getQueryData([...CONVERSATIONS_QUERY_KEY, "detail", GROUP_ID])).toBeUndefined();
    expect(queryClient.getQueryData(getMessagesQueryKey(GROUP_ID))).toBeUndefined();
    expect(queryClient.getQueryData([...MESSAGE_SEARCH_QUERY_KEY, GROUP_ID])).toBeUndefined();
    expect(hiddenSpy).toHaveBeenCalledWith(GROUP_ID);
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["combinedSearch"] });
  });

  it("invalidates messages and search when re-added via group_members_added", () => {
    const queryClient = new QueryClient();
    const departed = {
      ...makeActiveGroupSummary(),
      membership_status: "left" as const,
      can_modify_messages: false,
      active_member_count: null,
      viewer_role: null,
    };
    queryClient.setQueryData<ConversationListResponse>([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [departed],
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const parsed = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "group_members_added",
        event_id: "evt-4",
        occurred_at: NOW,
        payload: {
          conversation: {
            ...makeActiveGroupSummary(),
            membership_status: "active",
            viewer_role: "member",
            can_modify_messages: true,
          },
          active_member_count: 3,
          added_members: [],
          system_notices: [],
          effective_activity_at: NOW,
        },
      }),
    );
    expect(parsed).not.toBeNull();
    applyRealtimeServerEvent(queryClient, parsed!);

    const updatedItem = queryClient.getQueryData<ConversationListResponse>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ])?.items[0];
    expect(updatedItem?.membership_status).toBe("active");
    expect(updatedItem?.can_modify_messages).toBe(true);
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: getMessagesQueryKey(GROUP_ID) });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: [...MESSAGE_SEARCH_QUERY_KEY, GROUP_ID],
    });
  });
});
