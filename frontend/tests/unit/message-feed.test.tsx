import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MessageFeed } from "@/features/messaging/components/MessageFeed";
import type { FeedItem } from "@/features/messaging/types";

afterEach(cleanup);

const NOW = new Date(2026, 11, 26, 15, 0, 0);
const CURRENT_USER_ID = "user-me";
const PARTNER_ID = "user-marco";
const THIRD_USER_ID = "user-sofia";

function localIso(year: number, monthIndex: number, day: number, hour: number, minute: number) {
  return new Date(year, monthIndex, day, hour, minute, 0).toISOString();
}

describe("MessageFeed", () => {
  it("shows the empty prompt when there are no messages", () => {
    render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={[]}
        emptyPrompt="No messages yet. Say hello to start the conversation."
        now={NOW}
      />,
    );

    expect(
      screen.getByText("No messages yet. Say hello to start the conversation."),
    ).toBeInTheDocument();
  });

  it("renders DM messages chronologically with day separators, own right / partner left alignment, and no sender names", () => {
    const items: FeedItem[] = [
      {
        kind: "user_message",
        id: "m-1",
        seq: 1,
        senderId: PARTNER_ID,
        senderDisplayName: "Marco Diaz",
        body: "Older message from Marco",
        createdAt: localIso(2026, 11, 21, 14, 5),
      },
      {
        kind: "user_message",
        id: "m-2",
        seq: 2,
        senderId: CURRENT_USER_ID,
        senderDisplayName: "Valentino Carmona",
        body: "Reply yesterday",
        createdAt: localIso(2026, 11, 25, 0, 5),
      },
      {
        kind: "user_message",
        id: "m-3",
        seq: 3,
        senderId: PARTNER_ID,
        senderDisplayName: "Marco Diaz",
        body: "Check https://example.com and *literal*",
        createdAt: localIso(2026, 11, 26, 9, 30),
      },
    ];

    render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={items}
        now={NOW}
      />,
    );

    expect(screen.getByText("21 December 2026")).toBeInTheDocument();
    expect(screen.getByText("Yesterday")).toBeInTheDocument();
    expect(screen.getByText("Today")).toBeInTheDocument();

    const feed = screen.getByRole("log", { name: /messages/i });
    const messageElements = within(feed).getAllByTestId(/^message-bubble-/);
    expect(messageElements.map((el) => el.getAttribute("data-testid"))).toEqual([
      "message-bubble-m-1",
      "message-bubble-m-2",
      "message-bubble-m-3",
    ]);

    expect(messageElements[0]).toHaveAttribute("data-alignment", "left");
    expect(messageElements[1]).toHaveAttribute("data-alignment", "right");
    expect(messageElements[2]).toHaveAttribute("data-alignment", "left");

    // DM bubbles omit sender display names for both own and partner messages
    expect(screen.queryByText("Marco Diaz")).not.toBeInTheDocument();
    expect(screen.queryByText("Valentino Carmona")).not.toBeInTheDocument();

    // Exact 24-hour times including midnight 00:05
    expect(within(messageElements[0]!).getByText("14:05")).toBeInTheDocument();
    expect(within(messageElements[1]!).getByText("00:05")).toBeInTheDocument();
    expect(within(messageElements[2]!).getByText("09:30")).toBeInTheDocument();

    // Linkified safe URL and literal formatting
    const link = screen.getByRole("link", { name: "https://example.com" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText(/\*literal\*/)).toBeInTheDocument();
  });

  it("shows full date and time on hover/focus tooltip and tap/keyboard popover, and Escape stops propagation", async () => {
    const user = userEvent.setup();
    const windowKeyDown = vi.fn();
    window.addEventListener("keydown", windowKeyDown);

    const items: FeedItem[] = [
      {
        kind: "user_message",
        id: "m-1",
        seq: 1,
        senderId: PARTNER_ID,
        senderDisplayName: "Marco Diaz",
        body: "Inspect my timestamp",
        createdAt: localIso(2026, 11, 21, 14, 5),
      },
    ];

    try {
      render(
        <MessageFeed
          conversationType="dm"
          currentUserId={CURRENT_USER_ID}
          items={items}
          now={NOW}
        />,
      );

      const timeButton = screen.getByRole("button", {
        name: "Message details, sent 21 December 2026, 14:05",
      });

      // Hover shows non-blocking tooltip
      await user.hover(timeButton);
      expect(screen.getByRole("tooltip")).toHaveTextContent("21 December 2026, 14:05");
      await user.unhover(timeButton);
      expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

      // Click / Enter toggles persistent detail popover
      await user.click(timeButton);
      expect(timeButton).toHaveAttribute("aria-expanded", "true");
      expect(screen.getByText("21 December 2026, 14:05")).toBeInTheDocument();

      // Escape closes the popover and stops propagation so active conversation stays open
      await user.keyboard("{Escape}");
      expect(timeButton).toHaveAttribute("aria-expanded", "false");
      expect(windowKeyDown).not.toHaveBeenCalled();
    } finally {
      window.removeEventListener("keydown", windowKeyDown);
    }
  });

  it("exposes Load older messages button and preserves scroll reading position when older messages prepend", async () => {
    const user = userEvent.setup();
    const onLoadOlder = vi.fn();

    const newerItems: FeedItem[] = [
      {
        kind: "user_message",
        id: "m-2",
        seq: 2,
        senderId: PARTNER_ID,
        senderDisplayName: "Marco Diaz",
        body: "Newer message",
        createdAt: localIso(2026, 11, 26, 10, 0),
      },
    ];

    const { rerender } = render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={newerItems}
        hasMore
        isLoadingOlder={false}
        onLoadOlder={onLoadOlder}
        now={NOW}
      />,
    );

    const scroller = screen.getByTestId("message-feed-scroll");
    Object.defineProperty(scroller, "scrollHeight", { configurable: true, value: 400 });
    Object.defineProperty(scroller, "scrollTop", { configurable: true, value: 50, writable: true });

    const loadOlderButton = screen.getByRole("button", { name: "Load older messages" });
    await user.click(loadOlderButton);
    expect(onLoadOlder).toHaveBeenCalledTimes(1);

    // Simulate prepended older item increasing scrollHeight by 250px
    Object.defineProperty(scroller, "scrollHeight", { configurable: true, value: 650 });
    const combinedItems: FeedItem[] = [
      {
        kind: "user_message",
        id: "m-1",
        seq: 1,
        senderId: CURRENT_USER_ID,
        senderDisplayName: "Valentino",
        body: "Older message",
        createdAt: localIso(2026, 11, 26, 9, 0),
      },
      ...newerItems,
    ];

    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={combinedItems}
        hasMore={false}
        isLoadingOlder={false}
        onLoadOlder={onLoadOlder}
        now={NOW}
      />,
    );

    expect(scroller.scrollTop).toBe(300);

    // Scrolling near top triggers onLoadOlder when hasMore is true
    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={combinedItems}
        hasMore
        isLoadingOlder={false}
        onLoadOlder={onLoadOlder}
        now={NOW}
      />,
    );
    scroller.scrollTop = 20;
    fireEvent.scroll(scroller);
    expect(onLoadOlder).toHaveBeenCalledTimes(2);
  });

  it("supports the reusable group seam with left-aligned sender display_name, own name omitted, and centered system notice", () => {
    const items: FeedItem[] = [
      {
        kind: "system_notice",
        id: "sys-1",
        seq: 1,
        text: "Marco Diaz created the group",
        createdAt: localIso(2026, 11, 26, 8, 0),
      },
      {
        kind: "user_message",
        id: "g-1",
        seq: 2,
        senderId: THIRD_USER_ID,
        senderDisplayName: "Sofia  Lopez",
        body: "Welcome everyone!",
        createdAt: localIso(2026, 11, 26, 8, 1),
      },
      {
        kind: "user_message",
        id: "g-2",
        seq: 3,
        senderId: CURRENT_USER_ID,
        senderDisplayName: "Valentino Carmona",
        body: "Thanks Sofia",
        createdAt: localIso(2026, 11, 26, 8, 2),
      },
    ];

    render(
      <MessageFeed
        conversationType="group"
        currentUserId={CURRENT_USER_ID}
        items={items}
        now={NOW}
      />,
    );

    const notice = screen.getByTestId("system-notice-sys-1");
    expect(notice).toHaveTextContent("Marco Diaz created the group");
    expect(within(notice).queryByText("08:00")).not.toBeInTheDocument();

    const otherBubble = screen.getByTestId("message-bubble-g-1");
    expect(otherBubble).toHaveAttribute("data-alignment", "left");
    const senderLabel = within(otherBubble).getByText("Sofia  Lopez", {
      normalizer: (text) => text,
    });
    expect(senderLabel.className).toContain("whitespace-pre");

    const ownBubble = screen.getByTestId("message-bubble-g-2");
    expect(ownBubble).toHaveAttribute("data-alignment", "right");
    expect(within(ownBubble).queryByText("Valentino Carmona")).not.toBeInTheDocument();
  });
});
