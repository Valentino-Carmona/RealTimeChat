import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import {
  CONVERSATIONS_QUERY_KEY,
  toConversationSummary,
} from "@/features/conversations/api";
import type { ConversationListResponse } from "@/features/conversations/types";
import { useDraftStore } from "@/features/messaging/draft-store";
import {
  capPastedText,
  COUNTER_SHOW_THRESHOLD,
  COUNTER_WARN_THRESHOLD,
  countCodePoints,
  getCounterState,
  isMessageBlank,
  isWithinEditDeleteWindow,
  MAX_MESSAGE_LENGTH,
  sliceCodePoints,
} from "@/features/messaging/validation";
import { applyRealtimeServerEvent } from "@/features/realtime/event-handlers";
import type { DmUnhiddenEvent } from "@/features/realtime/types";

describe("message validation helpers", () => {
  it("exports expected length and threshold constants", () => {
    expect(MAX_MESSAGE_LENGTH).toBe(2000);
    expect(COUNTER_SHOW_THRESHOLD).toBe(1800);
    expect(COUNTER_WARN_THRESHOLD).toBe(1950);
  });

  it("counts Unicode code points accurately for emojis and ZWJ sequences", () => {
    expect(countCodePoints("")).toBe(0);
    expect(countCodePoints("hello")).toBe(5);
    expect(countCodePoints("👋")).toBe(1);
    expect(countCodePoints("👋".repeat(2000))).toBe(2000);
    // Family ZWJ sequence is 7 code points (not UTF-16 length 11).
    const zwjFamily = "👨‍👩‍👧‍👦";
    expect(zwjFamily.length).toBe(11);
    expect(countCodePoints(zwjFamily)).toBe(7);
  });

  it("slices by Unicode code point without splitting surrogate pairs", () => {
    const text = "a👋b🚀c";
    expect(sliceCodePoints(text, 2)).toBe("a👋");
    expect(sliceCodePoints(text, 4)).toBe("a👋b🚀");
    expect(sliceCodePoints(text, 10)).toBe(text);
  });

  it("caps pasted text to remaining capacity and flags truncation", () => {
    const existing = "👋".repeat(1998);
    const fit = capPastedText(existing, "🚀🚀");
    expect(fit).toEqual({
      textToInsert: "🚀🚀",
      truncated: false,
    });

    const over = capPastedText(existing, "🚀🚀🔥");
    expect(over).toEqual({
      textToInsert: "🚀🚀",
      truncated: true,
    });
    expect(countCodePoints(existing + over.textToInsert)).toBe(2000);

    const full = "a".repeat(2000);
    expect(capPastedText(full, "x")).toEqual({
      textToInsert: "",
      truncated: true,
    });
  });

  it("checks blank messages after trimming outer whitespace", () => {
    expect(isMessageBlank("")).toBe(true);
    expect(isMessageBlank("   \t\n  ")).toBe(true);
    expect(isMessageBlank("  hi  ")).toBe(false);
    expect(isMessageBlank("👋")).toBe(false);
  });

  it("returns counter threshold bands correctly", () => {
    expect(getCounterState(0)).toEqual({
      visible: false,
      level: "hidden",
      count: 0,
      max: 2000,
      label: "",
      message: null,
    });
    expect(getCounterState(1799).visible).toBe(false);
    expect(getCounterState(1800)).toEqual({
      visible: true,
      level: "subtle",
      count: 1800,
      max: 2000,
      label: "1,800 / 2,000",
      message: null,
    });
    expect(getCounterState(1949).level).toBe("subtle");
    expect(getCounterState(1950)).toEqual({
      visible: true,
      level: "warning",
      count: 1950,
      max: 2000,
      label: "1,950 / 2,000",
      message: null,
    });
    expect(getCounterState(1999).level).toBe("warning");
    expect(getCounterState(2000)).toEqual({
      visible: true,
      level: "limit",
      count: 2000,
      max: 2000,
      label: "2,000 / 2,000",
      message: "Maximum 2,000 characters reached.",
    });
  });
});

describe("draft-store", () => {
  it("stores drafts per conversation, clears individually and globally, and never writes localStorage", () => {
    window.localStorage.clear();
    const store = useDraftStore.getState();
    store.clearAllDrafts();

    expect(store.getDraft("dm-1")).toBe("");

    store.setDraft("dm-1", "Hello Alice");
    store.setDraft("dm-2", "Hello Bob");
    expect(useDraftStore.getState().getDraft("dm-1")).toBe("Hello Alice");
    expect(useDraftStore.getState().getDraft("dm-2")).toBe("Hello Bob");

    store.clearDraft("dm-1");
    expect(useDraftStore.getState().getDraft("dm-1")).toBe("");
    expect(useDraftStore.getState().getDraft("dm-2")).toBe("Hello Bob");

    store.setDraft("dm-2", "");
    expect(useDraftStore.getState().drafts).toEqual({});

    store.setDraft("dm-3", "Temporary");
    store.clearAllDrafts();
    expect(useDraftStore.getState().drafts).toEqual({});
    expect(window.localStorage.length).toBe(0);
  });

  it("manages per-conversation replyTargets alongside drafts in memory", () => {
    window.localStorage.clear();
    const store = useDraftStore.getState();
    store.clearAllDrafts();

    const target = {
      messageId: "msg-1",
      seq: 10,
      senderId: "user-a",
      senderDisplayName: "Alice",
      bodySnippet: "Original text",
    };

    store.setReplyTarget("dm-1", target);
    expect(useDraftStore.getState().replyTargets["dm-1"]).toEqual(target);

    store.updateReplyTargetSnippet("dm-1", "msg-1", "Edited text");
    expect(useDraftStore.getState().replyTargets["dm-1"]?.bodySnippet).toBe("Edited text");

    // Non-matching messageId leaves target untouched
    store.updateReplyTargetSnippet("dm-1", "msg-other", "Wrong");
    expect(useDraftStore.getState().replyTargets["dm-1"]?.bodySnippet).toBe("Edited text");

    // clearReplyTarget removes only reply target, keeping text draft
    store.setDraft("dm-1", "Draft reply");
    store.clearReplyTarget("dm-1");
    expect(useDraftStore.getState().replyTargets["dm-1"]).toBeUndefined();
    expect(useDraftStore.getState().getDraft("dm-1")).toBe("Draft reply");

    // clearDraft clears both text draft and reply target
    store.setReplyTarget("dm-1", target);
    store.clearDraft("dm-1");
    expect(useDraftStore.getState().replyTargets["dm-1"]).toBeUndefined();
    expect(useDraftStore.getState().getDraft("dm-1")).toBe("");

    // clearAllDrafts clears both maps
    store.setDraft("dm-2", "Hello");
    store.setReplyTarget("dm-2", target);
    store.clearAllDrafts();
    expect(useDraftStore.getState().drafts).toEqual({});
    expect(useDraftStore.getState().replyTargets).toEqual({});
    expect(window.localStorage.length).toBe(0);
  });
});

describe("isWithinEditDeleteWindow", () => {
  it("evaluates the fixed 15-minute UTC window boundary accurately", () => {
    const createdAt = "2026-12-28T14:00:00Z";
    const createdMs = Date.parse(createdAt);
    expect(isWithinEditDeleteWindow(createdAt, createdMs)).toBe(true);
    expect(isWithinEditDeleteWindow(createdAt, createdMs + 14 * 60 * 1000)).toBe(true);
    expect(isWithinEditDeleteWindow(createdAt, createdMs + 15 * 60 * 1000)).toBe(true);
    expect(isWithinEditDeleteWindow(createdAt, createdMs + 15 * 60 * 1000 + 1)).toBe(false);
    expect(isWithinEditDeleteWindow("invalid-date", createdMs)).toBe(false);
  });
});

describe("conversation summary and snapshot lifecycle field mapping", () => {
  it("maps lastMessageIsDeleted and canModifyMessages in toConversationSummary", () => {
    const summary = toConversationSummary({
      id: "conv-1",
      type: "dm",
      partner: { id: "user-b", display_name: "Bob", username: "bob" },
      created_at: "2026-12-28T14:00:00Z",
      last_message_at: "2026-12-28T14:05:00Z",
      last_message_preview: "This message was deleted",
      last_message_sender_id: "user-a",
      last_message_is_deleted: true,
      can_modify_messages: false,
    });
    expect(summary.lastMessageIsDeleted).toBe(true);
    expect(summary.canModifyMessages).toBe(false);

    const defaults = toConversationSummary({
      id: "conv-2",
      type: "dm",
      partner: { id: "user-c", display_name: "Carol", username: "carol" },
      created_at: "2026-12-28T14:00:00Z",
      last_message_at: null,
    });
    expect(defaults.lastMessageIsDeleted).toBe(false);
    expect(defaults.canModifyMessages).toBe(true);
  });

  it("propagates last_message_is_deleted and can_modify_messages through toCachedSummary", () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY, {
      items: [],
    });

    const event: DmUnhiddenEvent = {
      v: 1,
      type: "dm_unhidden",
      event_id: "evt-1",
      occurred_at: "2026-12-28T14:10:00Z",
      payload: {
        conversation: {
          id: "conv-1",
          type: "dm",
          title: "Bob",
          partner: { id: "user-b", display_name: "Bob", username: "bob" },
          created_at: "2026-12-28T14:00:00Z",
          last_message_at: "2026-12-28T14:05:00Z",
          effective_activity_at: "2026-12-28T14:05:00Z",
          last_message_preview: "This message was deleted",
          last_message_sender_id: "user-a",
          unread_count: 0,
          first_unread_seq: null,
          last_read_seq: 1,
          is_blocked_by_me: false,
          last_message_is_deleted: true,
          can_modify_messages: false,
        },
      },
    };

    applyRealtimeServerEvent(queryClient, event);

    const cached = queryClient.getQueryData<ConversationListResponse>(CONVERSATIONS_QUERY_KEY);
    expect(cached?.items[0]?.last_message_is_deleted).toBe(true);
    expect(cached?.items[0]?.can_modify_messages).toBe(false);
  });
});
