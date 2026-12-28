import { type InfiniteData, QueryClient } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getMessagesQueryKey } from "@/features/messaging/api";
import { QuotedMessagePreview } from "@/features/messaging/components/QuotedMessagePreview";
import { QuotedReplyBanner } from "@/features/messaging/components/QuotedReplyBanner";
import { useDraftStore } from "@/features/messaging/draft-store";
import type { MessagePageResponse, QuotedMessageFeedItem } from "@/features/messaging/types";
import { applyRealtimeServerEvent } from "@/features/realtime/event-handlers";
import type { MessageCreatedEvent } from "@/features/realtime/types";

function makeQuoted(overrides: Partial<QuotedMessageFeedItem> = {}): QuotedMessageFeedItem {
  return {
    id: "orig-1",
    seq: 1,
    senderId: "user-alice",
    senderDisplayName: "Alice Vance",
    bodySnippet: "Meet at 4 near the station",
    isDeleted: false,
    isVisibleToViewer: true,
    ...overrides,
  };
}

describe("QuotedReplyBanner (US-33)", () => {
  beforeEach(() => {
    useDraftStore.getState().clearAllDrafts();
  });

  it("displays 'You' when quoting own message and live display_name otherwise", () => {
    const { rerender } = render(
      <QuotedReplyBanner
        target={{
          messageId: "m-1",
          seq: 1,
          senderId: "user-me",
          senderDisplayName: "My Name",
          bodySnippet: "Note to self",
        }}
        currentUserId="user-me"
        onCancel={vi.fn()}
      />,
    );

    expect(screen.getByText("You")).toBeTruthy();
    expect(screen.getByText("Note to self")).toBeTruthy();

    rerender(
      <QuotedReplyBanner
        target={{
          messageId: "m-2",
          seq: 2,
          senderId: "user-alice",
          senderDisplayName: "Alice Renamed",
          bodySnippet: "Meet at 5",
        }}
        currentUserId="user-me"
        onCancel={vi.fn()}
      />,
    );

    expect(screen.getByText("Alice Renamed")).toBeTruthy();
    expect(screen.getByText("Meet at 5")).toBeTruthy();
  });

  it("invokes onCancel when Cancel reply button is clicked and leaves text draft intact", () => {
    const store = useDraftStore.getState();
    store.setDraft("conv-1", "Keep this draft text");
    store.setReplyTarget("conv-1", {
      messageId: "m-1",
      seq: 1,
      senderId: "user-alice",
      senderDisplayName: "Alice Vance",
      bodySnippet: "Original text",
    });

    const onCancel = vi.fn(() => {
      useDraftStore.getState().clearReplyTarget("conv-1");
    });

    render(
      <QuotedReplyBanner
        target={useDraftStore.getState().replyTargets["conv-1"]!}
        currentUserId="user-me"
        onCancel={onCancel}
      />,
    );

    const cancelButton = screen.getByRole("button", { name: "Cancel reply" });
    expect(cancelButton.className).toContain("min-h-11");
    expect(cancelButton.className).toContain("min-w-11");
    fireEvent.click(cancelButton);

    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(useDraftStore.getState().replyTargets["conv-1"]).toBeUndefined();
    expect(useDraftStore.getState().getDraft("conv-1")).toBe("Keep this draft text");
  });

  it("preserves reply target per conversation and clears on clearDraft", () => {
    const store = useDraftStore.getState();
    store.setReplyTarget("conv-a", {
      messageId: "m-a",
      seq: 1,
      senderId: "user-alice",
      senderDisplayName: "Alice",
      bodySnippet: "Hello A",
    });
    store.setReplyTarget("conv-b", {
      messageId: "m-b",
      seq: 2,
      senderId: "user-bob",
      senderDisplayName: "Bob",
      bodySnippet: "Hello B",
    });

    expect(useDraftStore.getState().replyTargets["conv-a"]?.messageId).toBe("m-a");
    expect(useDraftStore.getState().replyTargets["conv-b"]?.messageId).toBe("m-b");

    store.clearDraft("conv-a");
    expect(useDraftStore.getState().replyTargets["conv-a"]).toBeUndefined();
    expect(useDraftStore.getState().replyTargets["conv-b"]?.messageId).toBe("m-b");
  });
});

describe("QuotedMessagePreview (US-33)", () => {
  it("renders clickable quote button with 'You' for own original and live display_name for other", () => {
    const onJump = vi.fn();
    const { rerender } = render(
      <QuotedMessagePreview
        quoted={makeQuoted({ senderId: "user-me", senderDisplayName: "Me" })}
        currentUserId="user-me"
        onJump={onJump}
      />,
    );

    expect(screen.getByText("You")).toBeTruthy();
    const btn = screen.getByRole("button");
    expect(btn.className).toContain("min-h-11");
    fireEvent.click(btn);
    expect(onJump).toHaveBeenCalledWith("orig-1");

    rerender(
      <QuotedMessagePreview
        quoted={makeQuoted({ senderId: "user-alice", senderDisplayName: "Alice Live" })}
        currentUserId="user-me"
        onJump={onJump}
      />,
    );
    expect(screen.getByText("Alice Live")).toBeTruthy();
  });

  it("renders 'This message was deleted' when quoted original is deleted with zero original text", () => {
    render(
      <QuotedMessagePreview
        quoted={makeQuoted({ isDeleted: true, bodySnippet: null })}
        currentUserId="user-me"
        onJump={vi.fn()}
      />,
    );

    expect(screen.getByText("This message was deleted")).toBeTruthy();
    expect(screen.queryByText("Meet at 4 near the station")).toBeNull();
  });

  it("renders 'Original message unavailable' when quoted original is not visible to viewer", () => {
    const onJump = vi.fn();
    render(
      <QuotedMessagePreview
        quoted={makeQuoted({ isVisibleToViewer: false, bodySnippet: null })}
        currentUserId="user-me"
        onJump={onJump}
      />,
    );

    expect(screen.getByText("Original message unavailable")).toBeTruthy();
    expect(screen.queryByText("Meet at 4 near the station")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    expect(onJump).not.toHaveBeenCalled();
  });

  it("applies whitespace-pre to author labels in QuotedReplyBanner and QuotedMessagePreview", () => {
    const authorName = "Alice   Vance";
    const byExactAuthor = (_: string, node: Element | null) =>
      node?.tagName === "SPAN" && node.textContent === authorName;

    const { unmount } = render(
      <QuotedReplyBanner
        target={{
          messageId: "m-1",
          seq: 1,
          senderId: "user-alice",
          senderDisplayName: authorName,
          bodySnippet: "Double spaces",
        }}
        currentUserId="user-me"
        onCancel={vi.fn()}
      />,
    );
    expect(screen.getByText(byExactAuthor).className).toContain("whitespace-pre");
    unmount();

    const { rerender } = render(
      <QuotedMessagePreview
        quoted={makeQuoted({ senderDisplayName: authorName, isDeleted: true, bodySnippet: null })}
        currentUserId="user-me"
      />,
    );
    expect(screen.getByText(byExactAuthor).className).toContain("whitespace-pre");

    rerender(
      <QuotedMessagePreview
        quoted={makeQuoted({ senderDisplayName: authorName })}
        currentUserId="user-me"
      />,
    );
    expect(screen.getByText(byExactAuthor).className).toContain("whitespace-pre");

    rerender(
      <QuotedMessagePreview
        quoted={makeQuoted({ senderDisplayName: authorName })}
        currentUserId="user-me"
        onJump={vi.fn()}
      />,
    );
    expect(screen.getByText(byExactAuthor).className).toContain("whitespace-pre");
  });
});

describe("applyRealtimeServerEvent message_created quoted_message (US-33)", () => {
  it("preserves quoted_message and additive lifecycle fields when appending to messages cache", () => {
    const queryClient = new QueryClient();
    const convId = "conv-1";
    queryClient.setQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey(convId),
      {
        pages: [
          {
            items: [
              {
                id: "orig-1",
                seq: 1,
                conversation_id: convId,
                sender_id: "user-alice",
                sender_display_name: "Alice",
                body: "Original text",
                created_at: "2026-12-28T14:00:00Z",
              },
            ],
            has_more: false,
            next_cursor: null,
          },
        ],
        pageParams: [undefined],
      },
    );

    const event: MessageCreatedEvent = {
      v: 1,
      type: "message_created",
      event_id: "evt-1",
      occurred_at: "2026-12-28T14:01:00Z",
      payload: {
        conversation: {
          id: convId,
          type: "dm",
          title: "Alice",
          partner: { id: "user-alice", display_name: "Alice", username: "alice" },
          created_at: "2026-12-28T13:00:00Z",
          last_message_at: "2026-12-28T14:01:00Z",
          effective_activity_at: "2026-12-28T14:01:00Z",
          last_message_preview: "Reply text",
          last_message_sender_id: "user-bob",
          unread_count: 1,
          first_unread_seq: 2,
          last_read_seq: 1,
          is_blocked_by_me: false,
          last_message_is_deleted: false,
          can_modify_messages: true,
        },
        message: {
          id: "reply-1",
          seq: 2,
          conversation_id: convId,
          sender_id: "user-bob",
          sender_display_name: "Bob",
          body: "Reply text",
          created_at: "2026-12-28T14:01:00Z",
          edited_at: null,
          is_deleted: false,
          deleted_at: null,
          quoted_message: {
            id: "orig-1",
            seq: 1,
            sender_id: "user-alice",
            sender_display_name: "Alice",
            body_snippet: "Original text",
            is_deleted: false,
            is_visible_to_viewer: true,
          },
        },
      },
    };

    applyRealtimeServerEvent(queryClient, event);

    const cached = queryClient.getQueryData<InfiniteData<MessagePageResponse, string | undefined>>(
      getMessagesQueryKey(convId),
    );
    const appended = cached?.pages[0]?.items.find((m) => m.id === "reply-1");
    expect(appended).toBeDefined();
    expect(appended?.quoted_message).toEqual({
      id: "orig-1",
      seq: 1,
      sender_id: "user-alice",
      sender_display_name: "Alice",
      body_snippet: "Original text",
      is_deleted: false,
      is_visible_to_viewer: true,
    });
    expect(appended?.edited_at).toBeNull();
    expect(appended?.is_deleted).toBe(false);
    expect(appended?.deleted_at).toBeNull();
  });
});
