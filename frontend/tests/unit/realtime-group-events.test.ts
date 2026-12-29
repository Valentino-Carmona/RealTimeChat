import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import {
  COMBINED_SEARCH_QUERY_KEY,
  CONVERSATIONS_QUERY_KEY,
  GROUP_DETAIL_QUERY_KEY,
  getConversationsFilterKey,
} from "../../src/features/conversations/api";
import type {
  ConversationListResponse,
  GroupDetailResponse,
} from "../../src/features/conversations/types";
import { getMessagesQueryKey } from "../../src/features/messaging/api";
import {
  applyRealtimeServerEvent,
  parseRealtimeServerEvent,
} from "../../src/features/realtime/event-handlers";

function makeClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
}

describe("realtime group events", () => {
  it("parses and applies group_created into all and groups caches only", () => {
    const queryClient = makeClient();
    queryClient.setQueryData<ConversationListResponse>(getConversationsFilterKey("all"), {
      items: [],
    });
    queryClient.setQueryData<ConversationListResponse>(getConversationsFilterKey("groups"), {
      items: [],
    });
    queryClient.setQueryData<ConversationListResponse>(getConversationsFilterKey("dm"), {
      items: [],
    });
    queryClient.setQueryData<ConversationListResponse>(getConversationsFilterKey("unread"), {
      items: [],
    });

    const raw = JSON.stringify({
      v: 1,
      type: "group_created",
      event_id: "evt-1",
      occurred_at: "2026-12-29T10:00:00Z",
      payload: {
        conversation: {
          id: "grp-1",
          type: "group",
          title: "Study Group",
          partner: null,
          created_at: "2026-12-29T10:00:00Z",
          last_message_at: "2026-12-29T10:00:00Z",
          effective_activity_at: "2026-12-29T10:00:00Z",
          last_message_preview: "Elena created the group",
          last_message_sender_id: "u-elena",
          last_message_sender_display_name: "Elena",
          last_message_kind: "system_notice",
          unread_count: 0,
          first_unread_seq: null,
          last_read_seq: null,
          group_description: "Algo prep",
          active_member_count: 2,
          viewer_role: "admin",
        },
        system_notice: {
          id: "n-1",
          seq: 10,
          conversation_id: "grp-1",
          kind: "system_notice",
          system_notice_type: "group_created",
          sender_id: "u-elena",
          sender_display_name: "Elena",
          body: "Elena created the group",
          created_at: "2026-12-29T10:00:00Z",
        },
      },
    });

    const event = parseRealtimeServerEvent(raw);
    expect(event).not.toBeNull();
    applyRealtimeServerEvent(queryClient, event!);

    expect(
      queryClient.getQueryData<ConversationListResponse>(getConversationsFilterKey("all"))?.items,
    ).toHaveLength(1);
    expect(
      queryClient.getQueryData<ConversationListResponse>(getConversationsFilterKey("groups"))
        ?.items,
    ).toHaveLength(1);
    expect(
      queryClient.getQueryData<ConversationListResponse>(getConversationsFilterKey("dm"))?.items,
    ).toHaveLength(0);
    expect(
      queryClient.getQueryData<ConversationListResponse>(getConversationsFilterKey("unread"))
        ?.items,
    ).toHaveLength(0);
  });

  it("handles group_updated renamed vs description_updated preserving sidebar order", () => {
    const queryClient = makeClient();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    queryClient.setQueryData<ConversationListResponse>(getConversationsFilterKey("all"), {
      items: [
        {
          id: "grp-top",
          type: "group",
          title: "Newer Group",
          partner: null,
          created_at: "2026-12-29T11:00:00Z",
          last_message_at: "2026-12-29T11:00:00Z",
          effective_activity_at: "2026-12-29T11:00:00Z",
          unread_count: 0,
        },
        {
          id: "grp-1",
          type: "group",
          title: "Study Group",
          partner: null,
          created_at: "2026-12-29T10:00:00Z",
          last_message_at: "2026-12-29T10:00:00Z",
          effective_activity_at: "2026-12-29T10:00:00Z",
          last_message_preview: "Elena created the group",
          last_message_kind: "system_notice",
          unread_count: 0,
          group_description: "Old desc",
        },
      ],
    });
    queryClient.setQueryData<GroupDetailResponse>([...GROUP_DETAIL_QUERY_KEY, "grp-1"], {
      id: "grp-1",
      name: "Study Group",
      description: "Old desc",
      created_at: "2026-12-29T10:00:00Z",
      active_member_count: 2,
      max_members: 100,
      viewer_role: "member",
      members: [],
    });
    queryClient.setQueryData(getMessagesQueryKey("grp-1"), {
      pages: [{ items: [], has_more: false, next_cursor: null }],
      pageParams: [undefined],
    });

    // 1. Description-only update: does NOT reorder sidebar
    const descEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "group_updated",
        event_id: "evt-desc",
        occurred_at: "2026-12-29T12:00:00Z",
        payload: {
          conversation_id: "grp-1",
          action: "description_updated",
          group_name: "Study Group",
          group_description: "New desc",
          read_only_for_viewer: false,
          system_notice: null,
          effective_activity_at: "2026-12-29T10:00:00Z",
          affected_user_ids: ["u-elena"],
        },
      }),
    );
    expect(descEvent).not.toBeNull();
    applyRealtimeServerEvent(queryClient, descEvent!);

    const afterDesc = queryClient.getQueryData<ConversationListResponse>(
      getConversationsFilterKey("all"),
    )!;
    expect(afterDesc.items.map((i) => i.id)).toEqual(["grp-top", "grp-1"]);
    expect(afterDesc.items[1]?.group_description).toBe("New desc");
    expect(
      queryClient.getQueryData<GroupDetailResponse>([...GROUP_DETAIL_QUERY_KEY, "grp-1"])
        ?.description,
    ).toBe("New desc");

    // 2. Rename update: moves group to top, updates title & preview, invalidates combinedSearch
    const renameEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "group_updated",
        event_id: "evt-ren",
        occurred_at: "2026-12-29T12:05:00Z",
        payload: {
          conversation_id: "grp-1",
          action: "renamed",
          group_name: "Algorithms Study",
          group_description: "New desc",
          read_only_for_viewer: false,
          system_notice: {
            id: "n-ren",
            seq: 20,
            conversation_id: "grp-1",
            kind: "system_notice",
            system_notice_type: "group_renamed",
            sender_id: "u-elena",
            sender_display_name: "Elena",
            body: "Elena renamed the group to Algorithms Study",
            created_at: "2026-12-29T12:05:00Z",
          },
          effective_activity_at: "2026-12-29T12:05:00Z",
          affected_user_ids: ["u-elena"],
        },
      }),
    );
    applyRealtimeServerEvent(queryClient, renameEvent!);

    const afterRename = queryClient.getQueryData<ConversationListResponse>(
      getConversationsFilterKey("all"),
    )!;
    expect(afterRename.items.map((i) => i.id)).toEqual(["grp-1", "grp-top"]);
    expect(afterRename.items[0]?.title).toBe("Algorithms Study");
    expect(afterRename.items[0]?.last_message_preview).toBe(
      "Elena renamed the group to Algorithms Study",
    );
    expect(afterRename.items[0]?.unread_count).toBe(0);
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: COMBINED_SEARCH_QUERY_KEY });

    // Legacy 004 notice shape handled without throwing
    const legacyEvent = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "group_updated",
        event_id: "evt-leg",
        occurred_at: "2026-12-29T12:06:00Z",
        payload: {
          conversation_id: "grp-1",
          action: "renamed",
          group_name: "Algo Legacy",
          read_only_for_viewer: false,
          system_notice: {
            id: "n-leg",
            seq: 21,
            text: "Elena renamed the group to Algo Legacy",
            created_at: "2026-12-29T12:06:00Z",
          },
          effective_activity_at: "2026-12-29T12:06:00Z",
          affected_user_ids: ["u-elena"],
        },
      }),
    );
    applyRealtimeServerEvent(queryClient, legacyEvent!);
    expect(
      queryClient.getQueryData<GroupDetailResponse>([...GROUP_DETAIL_QUERY_KEY, "grp-1"])?.name,
    ).toBe("Algo Legacy");
  });

  it("handles group_members_added merging and sorting member list deterministically", () => {
    const queryClient = makeClient();
    queryClient.setQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY, {
      items: [],
    });
    queryClient.setQueryData<GroupDetailResponse>([...GROUP_DETAIL_QUERY_KEY, "grp-1"], {
      id: "grp-1",
      name: "Study Group",
      description: null,
      created_at: "2026-12-29T10:00:00Z",
      active_member_count: 1,
      max_members: 100,
      viewer_role: "admin",
      members: [
        {
          id: "u-zoe",
          display_name: "Zoe",
          username: "zoe",
          role: "admin",
          joined_at: "2026-12-29T10:00:00Z",
        },
      ],
    });

    const event = parseRealtimeServerEvent(
      JSON.stringify({
        v: 1,
        type: "group_members_added",
        event_id: "evt-add",
        occurred_at: "2026-12-29T12:10:00Z",
        payload: {
          conversation: {
            id: "grp-1",
            type: "group",
            title: "Study Group",
            partner: null,
            created_at: "2026-12-29T10:00:00Z",
            last_message_at: "2026-12-29T12:10:00Z",
            effective_activity_at: "2026-12-29T12:10:00Z",
            last_message_preview: "Zoe added Ana",
            last_message_sender_id: "u-zoe",
            last_message_kind: "system_notice",
            unread_count: 0,
            first_unread_seq: null,
            last_read_seq: null,
            active_member_count: 3,
            viewer_role: "admin",
          },
          active_member_count: 3,
          added_members: [
            {
              id: "u-marco",
              display_name: "Marco",
              username: "marco",
              role: "member",
              joined_at: "2026-12-29T12:10:00Z",
            },
            {
              id: "u-ana",
              display_name: "Ana",
              username: "ana",
              role: "member",
              joined_at: "2026-12-29T12:10:00Z",
            },
          ],
          system_notices: [
            {
              id: "n-a1",
              seq: 30,
              conversation_id: "grp-1",
              kind: "system_notice",
              system_notice_type: "member_added",
              sender_id: "u-zoe",
              sender_display_name: "Zoe",
              body: "Zoe added Ana",
              created_at: "2026-12-29T12:10:00Z",
            },
          ],
          effective_activity_at: "2026-12-29T12:10:00Z",
        },
      }),
    );
    expect(event).not.toBeNull();
    applyRealtimeServerEvent(queryClient, event!);

    const detail = queryClient.getQueryData<GroupDetailResponse>([
      ...GROUP_DETAIL_QUERY_KEY,
      "grp-1",
    ])!;
    expect(detail.active_member_count).toBe(3);
    // Admins first (Zoe), then Regular Members alphabetically (Ana, Marco)
    expect(detail.members.map((m) => m.id)).toEqual(["u-zoe", "u-ana", "u-marco"]);
  });
});
