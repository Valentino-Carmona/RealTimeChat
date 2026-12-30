import { act, render, renderHook, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TypingIndicatorBubble } from "@/features/messaging/components/TypingIndicatorBubble";
import { MessageFeed } from "@/features/messaging/components/MessageFeed";
import { formatTypingLabel } from "@/features/messaging/date-format";
import type { UserMessageFeedItem } from "@/features/messaging/types";
import { useTypingEmitter } from "@/features/messaging/use-typing-emitter";
import { usePresenceTypingStore } from "@/features/realtime/presence-typing-store";
import { ConversationPanel } from "@/features/shell/components/ConversationPanel";
import type { ConversationSummary } from "@/features/shell/conversation-data";

const BASE_MSG: UserMessageFeedItem = {
  kind: "user_message",
  id: "m-1",
  seq: 1,
  conversationId: "conv-1",
  senderId: "u-bob",
  senderDisplayName: "Bob",
  body: "Hello there",
  createdAt: "2026-12-30T12:00:00Z",
};

const DM_CONV: ConversationSummary = {
  id: "conv-dm",
  type: "dm",
  title: "Alex",
  partnerId: "u-alex",
  partnerUsername: "alex",
  partnerPresence: { isOnline: true, lastSeenAt: null },
  lastMessageAt: "2026-12-30T12:00:00Z",
  effectiveActivityAt: "2026-12-30T12:00:00Z",
  unreadCount: 0,
};

const GROUP_CONV: ConversationSummary = {
  id: "conv-grp",
  type: "group",
  title: "Product Team",
  activeMemberCount: 4,
  membershipStatus: "active",
  lastMessageAt: "2026-12-30T12:00:00Z",
  effectiveActivityAt: "2026-12-30T12:00:00Z",
  unreadCount: 0,
};

describe("formatTypingLabel", () => {
  it("formats 0, 1, 2, and 3+ typers deterministically", () => {
    expect(formatTypingLabel([])).toBeNull();
    expect(formatTypingLabel([{ userId: "1", displayName: "Alex" }])).toBe("Alex is typing...");
    expect(
      formatTypingLabel([
        { userId: "1", displayName: "Alex" },
        { userId: "2", displayName: "Sam" },
      ]),
    ).toBe("Alex and Sam are typing...");
    expect(
      formatTypingLabel([
        { userId: "1", displayName: "Alex" },
        { userId: "2", displayName: "Sam" },
        { userId: "3", displayName: "Mia" },
      ]),
    ).toBe("Several people are typing...");
  });
});

describe("TypingIndicatorBubble", () => {
  it("renders nothing when typers list is empty", () => {
    const { container } = render(<TypingIndicatorBubble conversationType="dm" typers={[]} />);
    expect(container.firstChild).toBeNull();
  });

  it("renders DM bubble with 3 animated dots and accessible label", () => {
    const { container } = render(
      <TypingIndicatorBubble
        conversationType="dm"
        typers={[{ userId: "u-alex", displayName: "Alex" }]}
      />,
    );

    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Alex is typing...");
    expect(container.querySelectorAll(".typing-dot")).toHaveLength(3);
  });

  it("renders group bubble with visible formatted typing text and 3 animated dots", () => {
    const { container, rerender } = render(
      <TypingIndicatorBubble
        conversationType="group"
        typers={[
          { userId: "u-1", displayName: "Alex" },
          { userId: "u-2", displayName: "Sam" },
        ]}
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent("Alex and Sam are typing...");
    expect(container.querySelectorAll(".typing-dot")).toHaveLength(3);

    rerender(
      <TypingIndicatorBubble
        conversationType="group"
        typers={[
          { userId: "u-1", displayName: "Alex" },
          { userId: "u-2", displayName: "Sam" },
          { userId: "u-3", displayName: "Mia" },
        ]}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Several people are typing...");
  });
});

describe("MessageFeed typing bubble scroll stability", () => {
  it("shows typing bubble at bottom and hides it without yanking scroll when scrolled up", () => {
    render(
      <MessageFeed
        conversationType="dm"
        currentUserId="u-me"
        items={[BASE_MSG]}
        typers={[{ userId: "u-bob", displayName: "Bob" }]}
      />,
    );

    expect(screen.getByTestId("typing-indicator-bubble")).toBeInTheDocument();

    const scroller = screen.getByTestId("message-feed-scroll");
    Object.defineProperty(scroller, "scrollHeight", { value: 1200, configurable: true });
    Object.defineProperty(scroller, "clientHeight", { value: 400, configurable: true });
    Object.defineProperty(scroller, "scrollTop", { value: 100, writable: true, configurable: true });

    act(() => {
      scroller.dispatchEvent(new Event("scroll"));
    });

    expect(screen.queryByTestId("typing-indicator-bubble")).not.toBeInTheDocument();
    expect(scroller.scrollTop).toBe(100);
  });
});

describe("useTypingEmitter", () => {
  const sendFrame = vi.fn(() => true);

  beforeEach(() => {
    vi.useFakeTimers();
    sendFrame.mockClear();
    usePresenceTypingStore.getState().reset();
    usePresenceTypingStore.getState().setWsFrameSender(sendFrame);
  });

  afterEach(() => {
    vi.useRealTimers();
    usePresenceTypingStore.getState().reset();
  });

  it("throttles typing_start at 2.5s, stops after 3.5s pause, and stops on clear/unmount", () => {
    const { result, unmount } = renderHook(
      ({ convId }) => useTypingEmitter({ conversationId: convId }),
      { initialProps: { convId: "conv-1" } },
    );

    act(() => {
      result.current.notifyTyping("H");
    });
    expect(sendFrame).toHaveBeenCalledTimes(1);
    expect(sendFrame).toHaveBeenLastCalledWith({
      v: 1,
      type: "typing_start",
      payload: { conversation_id: "conv-1" },
    });

    // Rapid keystrokes within 2.5s do not resend typing_start.
    act(() => {
      vi.advanceTimersByTime(1000);
      result.current.notifyTyping("He");
      vi.advanceTimersByTime(1000);
      result.current.notifyTyping("Hel");
    });
    expect(sendFrame).toHaveBeenCalledTimes(1);

    // After 2.5s elapsed, refresh typing_start is sent.
    act(() => {
      vi.advanceTimersByTime(600);
      result.current.notifyTyping("Hell");
    });
    expect(sendFrame).toHaveBeenCalledTimes(2);
    expect(sendFrame).toHaveBeenLastCalledWith({
      v: 1,
      type: "typing_start",
      payload: { conversation_id: "conv-1" },
    });

    // After 3.5s of inactivity, typing_stop is sent.
    act(() => {
      vi.advanceTimersByTime(3500);
    });
    expect(sendFrame).toHaveBeenCalledTimes(3);
    expect(sendFrame).toHaveBeenLastCalledWith({
      v: 1,
      type: "typing_stop",
      payload: { conversation_id: "conv-1" },
    });

    // Clearing draft sends typing_stop immediately.
    act(() => {
      result.current.notifyTyping("Yo");
    });
    expect(sendFrame).toHaveBeenCalledTimes(4);
    act(() => {
      result.current.notifyTyping("");
    });
    expect(sendFrame).toHaveBeenCalledTimes(5);
    expect(sendFrame).toHaveBeenLastCalledWith({
      v: 1,
      type: "typing_stop",
      payload: { conversation_id: "conv-1" },
    });

    // Unmounting while typing sends typing_stop.
    act(() => {
      result.current.notifyTyping("Still typing");
    });
    expect(sendFrame).toHaveBeenCalledTimes(6);
    unmount();
    expect(sendFrame).toHaveBeenCalledTimes(7);
    expect(sendFrame).toHaveBeenLastCalledWith({
      v: 1,
      type: "typing_stop",
      payload: { conversation_id: "conv-1" },
    });
  });

  it("exposes explicit stopTyping for send completion", () => {
    const { result } = renderHook(() => useTypingEmitter({ conversationId: "conv-2" }));

    act(() => {
      result.current.notifyTyping("Draft");
    });
    expect(sendFrame).toHaveBeenCalledTimes(1);

    act(() => {
      result.current.stopTyping();
    });
    expect(sendFrame).toHaveBeenCalledTimes(2);
    expect(sendFrame).toHaveBeenLastCalledWith({
      v: 1,
      type: "typing_stop",
      payload: { conversation_id: "conv-2" },
    });
  });
});

describe("ConversationPanel dual header typing replacement", () => {
  it("temporarily replaces DM Line 2 Online status with typing text and restores on stop", () => {
    const { rerender } = render(
      <ConversationPanel conversation={DM_CONV} typingLabel={null} />,
    );
    expect(screen.getByText("Online")).toBeInTheDocument();
    expect(screen.getByText("@alex")).toBeInTheDocument();

    rerender(<ConversationPanel conversation={DM_CONV} typingLabel="Alex is typing..." />);
    expect(screen.getByText("Alex is typing...")).toBeInTheDocument();
    expect(screen.queryByText("Online")).not.toBeInTheDocument();
    expect(screen.getByText("@alex")).toBeInTheDocument();

    rerender(<ConversationPanel conversation={DM_CONV} typingLabel={null} />);
    expect(screen.getByText("Online")).toBeInTheDocument();
  });

  it("temporarily replaces group member count with typing text and restores on stop", () => {
    const { rerender } = render(
      <ConversationPanel conversation={GROUP_CONV} typingLabel={null} />,
    );
    expect(screen.getByText("4 members")).toBeInTheDocument();

    rerender(
      <ConversationPanel
        conversation={GROUP_CONV}
        typingLabel="Alex and Sam are typing..."
      />,
    );
    expect(screen.getByText("Alex and Sam are typing...")).toBeInTheDocument();
    expect(screen.queryByText("4 members")).not.toBeInTheDocument();

    rerender(<ConversationPanel conversation={GROUP_CONV} typingLabel={null} />);
    expect(screen.getByText("4 members")).toBeInTheDocument();
  });
});
