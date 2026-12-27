import "@testing-library/jest-dom/vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MessageFeed } from "@/features/messaging/components/MessageFeed";
import type { FeedItem, UserMessageFeedItem } from "@/features/messaging/types";

const NOW = new Date(2026, 11, 26, 15, 0, 0);
const CURRENT_USER_ID = "user-me";
const PARTNER_ID = "user-marco";

function makeMessage(seq: number, senderId = PARTNER_ID, body?: string): UserMessageFeedItem {
  return {
    kind: "user_message",
    id: `m-${seq}`,
    seq,
    senderId,
    senderDisplayName: senderId === CURRENT_USER_ID ? "Valentino" : "Marco Diaz",
    body: body ?? `Message ${seq}`,
    createdAt: new Date(2026, 11, 26, 10, Math.floor(seq / 60), seq % 60).toISOString(),
  };
}

function setScrollMetrics(
  el: HTMLElement,
  metrics: { scrollHeight: number; scrollTop: number; clientHeight: number },
) {
  Object.defineProperty(el, "scrollHeight", {
    configurable: true,
    value: metrics.scrollHeight,
  });
  Object.defineProperty(el, "clientHeight", {
    configurable: true,
    value: metrics.clientHeight,
  });
  Object.defineProperty(el, "scrollTop", {
    configurable: true,
    writable: true,
    value: metrics.scrollTop,
  });
}

type MockObserverCallback = (entries: Array<{ isIntersecting: boolean; target: Element }>) => void;

let observerInstances: Array<{
  callback: MockObserverCallback;
  observed: Element[];
  disconnect: ReturnType<typeof vi.fn>;
}> = [];

class MockIntersectionObserver {
  readonly callback: MockObserverCallback;
  readonly observed: Element[] = [];
  readonly disconnect = vi.fn();

  constructor(callback: MockObserverCallback) {
    this.callback = callback;
    observerInstances.push(this);
  }

  observe = (target: Element) => {
    this.observed.push(target);
  };

  unobserve = (target: Element) => {
    const idx = this.observed.indexOf(target);
    if (idx !== -1) {
      this.observed.splice(idx, 1);
    }
  };
}

beforeEach(() => {
  observerInstances = [];
  vi.stubGlobal("IntersectionObserver", MockIntersectionObserver);
  Object.defineProperty(document, "hidden", { configurable: true, value: false });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("MessageFeed unread divider and scroll navigation", () => {
  it("opens at bottom, renders 'Unread messages' divider directly above first unread when <=50 unread, clears read immediately, and persists during visit", () => {
    const onMarkRead = vi.fn();
    const items: FeedItem[] = [
      makeMessage(1, CURRENT_USER_ID),
      makeMessage(2, PARTNER_ID),
      makeMessage(3, PARTNER_ID),
    ];

    const { rerender } = render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={items}
        initialFirstUnreadSeq={2}
        initialUnreadCount={2}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    const separator = screen.getByRole("separator", { name: "Unread messages" });
    expect(separator).toBeInTheDocument();

    const feed = screen.getByRole("log", { name: /messages/i });
    const children = Array.from(feed.querySelectorAll("[data-testid]")).map((el) =>
      el.getAttribute("data-testid"),
    );
    const dividerIdx = children.indexOf("unread-divider");
    const msg2Idx = children.indexOf("message-bubble-m-2");
    expect(dividerIdx).toBeGreaterThan(-1);
    expect(msg2Idx).toBe(dividerIdx + 1);

    expect(onMarkRead).toHaveBeenCalledWith(3);

    // Even after parent clears unread count to 0, divider stays pinned during the same visit.
    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={items}
        initialFirstUnreadSeq={null}
        initialUnreadCount={0}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    expect(screen.getByRole("separator", { name: "Unread messages" })).toBeInTheDocument();
  });

  it("defers divider and read clearing for >50 unread until first unread is loaded and enters viewport, passing highestSeenBottomSeq", () => {
    const onMarkRead = vi.fn();
    const initialPage = Array.from({ length: 50 }, (_, idx) => makeMessage(idx + 11, PARTNER_ID));

    const { rerender } = render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={initialPage}
        hasMore
        initialFirstUnreadSeq={1}
        initialUnreadCount={60}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    // Initial page (seq 11..60) does not contain first unread (seq 1).
    expect(screen.queryByRole("separator", { name: "Unread messages" })).not.toBeInTheDocument();
    expect(onMarkRead).not.toHaveBeenCalled();

    const scroller = screen.getByTestId("message-feed-scroll");
    setScrollMetrics(scroller, { scrollHeight: 2000, scrollTop: 500, clientHeight: 400 });
    fireEvent.scroll(scroller);

    // New message seq 61 arrives while user is scrolled up (distanceFromBottom > 120).
    const withMsg61 = [...initialPage, makeMessage(61, PARTNER_ID)];
    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={withMsg61}
        hasMore
        initialFirstUnreadSeq={1}
        initialUnreadCount={60}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    expect(onMarkRead).not.toHaveBeenCalled();
    expect(screen.getByTestId("jump-to-latest-button")).toHaveAttribute(
      "aria-label",
      "Jump to latest, 1 new message",
    );

    // User scrolls up to load messages 1..10 (now seq 1..61 are loaded).
    const olderPage = Array.from({ length: 10 }, (_, idx) => makeMessage(idx + 1, PARTNER_ID));
    const fullItems = [...olderPage, ...withMsg61];
    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={fullItems}
        hasMore={false}
        initialFirstUnreadSeq={1}
        initialUnreadCount={60}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    // Divider is now rendered above m-1, but read is NOT cleared until m-1 enters viewport.
    expect(screen.getByRole("separator", { name: "Unread messages" })).toBeInTheDocument();
    expect(onMarkRead).not.toHaveBeenCalled();

    // IntersectionObserver reports m-1 is now visible in viewport.
    const latestObserver = observerInstances.at(-1);
    expect(latestObserver).toBeDefined();
    act(() => {
      latestObserver!.callback([
        {
          isIntersecting: true,
          target: screen.getByTestId("message-bubble-m-1"),
        },
      ]);
    });

    // Must pass highestSeenBottomSeq (60), leaving seq 61 unread!
    expect(onMarkRead).toHaveBeenCalledTimes(1);
    expect(onMarkRead).toHaveBeenCalledWith(60);
  });

  it("auto-scrolls gently near bottom honoring prefers-reduced-motion and marks read even when tab is hidden", () => {
    const onMarkRead = vi.fn();
    const scrollToMock = vi.fn();

    const matchMediaMock = vi.fn().mockImplementation((query: string) => ({
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    vi.stubGlobal("matchMedia", matchMediaMock);
    Object.defineProperty(document, "hidden", { configurable: true, value: true });

    const initialItems = [makeMessage(1, PARTNER_ID), makeMessage(2, PARTNER_ID)];
    const { rerender } = render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={initialItems}
        initialFirstUnreadSeq={null}
        initialUnreadCount={0}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    const scroller = screen.getByTestId("message-feed-scroll");
    setScrollMetrics(scroller, { scrollHeight: 1000, scrollTop: 550, clientHeight: 400 });
    Object.defineProperty(scroller, "scrollTo", { configurable: true, value: scrollToMock });
    fireEvent.scroll(scroller); // distanceFromBottom = 50 <= 120

    setScrollMetrics(scroller, { scrollHeight: 1120, scrollTop: 550, clientHeight: 400 });
    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={[...initialItems, makeMessage(3, PARTNER_ID)]}
        initialFirstUnreadSeq={null}
        initialUnreadCount={0}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    // With prefers-reduced-motion: reduce, behavior must be "auto"
    expect(scrollToMock).toHaveBeenCalledWith({ top: 1120, behavior: "auto" });
    // Immediate read marking even when document.hidden === true
    expect(onMarkRead).toHaveBeenCalledWith(3);
  });

  it("uses smooth scroll when prefers-reduced-motion is not set", () => {
    const onMarkRead = vi.fn();
    const scrollToMock = vi.fn();

    vi.stubGlobal(
      "matchMedia",
      vi.fn().mockImplementation(() => ({
        matches: false,
        media: "",
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );

    const initialItems = [makeMessage(1, PARTNER_ID)];
    const { rerender } = render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={initialItems}
        initialFirstUnreadSeq={null}
        initialUnreadCount={0}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    const scroller = screen.getByTestId("message-feed-scroll");
    setScrollMetrics(scroller, { scrollHeight: 1000, scrollTop: 580, clientHeight: 400 });
    Object.defineProperty(scroller, "scrollTo", { configurable: true, value: scrollToMock });
    fireEvent.scroll(scroller); // distance = 20 <= 120

    setScrollMetrics(scroller, { scrollHeight: 1100, scrollTop: 580, clientHeight: 400 });
    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={[...initialItems, makeMessage(2, PARTNER_ID)]}
        initialFirstUnreadSeq={null}
        initialUnreadCount={0}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    expect(scrollToMock).toHaveBeenCalledWith({ top: 1100, behavior: "smooth" });
    expect(onMarkRead).toHaveBeenCalledWith(2);
  });

  it("keeps scrollTop stable when scrolled up, increments waiting count on Jump to latest, and clears on click", async () => {
    const user = userEvent.setup();
    const onMarkRead = vi.fn();
    const scrollToMock = vi.fn();

    const initialItems = [makeMessage(1, PARTNER_ID), makeMessage(2, PARTNER_ID)];
    const { rerender } = render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={initialItems}
        initialFirstUnreadSeq={null}
        initialUnreadCount={0}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    const scroller = screen.getByTestId("message-feed-scroll");
    setScrollMetrics(scroller, { scrollHeight: 1200, scrollTop: 300, clientHeight: 400 });
    Object.defineProperty(scroller, "scrollTo", { configurable: true, value: scrollToMock });
    fireEvent.scroll(scroller); // distance = 500 > 120

    expect(screen.getByRole("button", { name: "Jump to latest" })).toBeInTheDocument();

    // Two incoming messages arrive while scrolled up.
    setScrollMetrics(scroller, { scrollHeight: 1400, scrollTop: 300, clientHeight: 400 });
    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={[...initialItems, makeMessage(3, PARTNER_ID), makeMessage(4, PARTNER_ID)]}
        initialFirstUnreadSeq={null}
        initialUnreadCount={0}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    expect(scroller.scrollTop).toBe(300);
    expect(onMarkRead).not.toHaveBeenCalled();

    const jumpBtn = screen.getByRole("button", { name: "Jump to latest, 2 new messages" });
    expect(jumpBtn).toBeInTheDocument();

    await user.click(jumpBtn);

    expect(scrollToMock).toHaveBeenCalledWith({ top: 1400, behavior: "auto" });
    expect(screen.queryByTestId("jump-to-latest-button")).not.toBeInTheDocument();
    expect(onMarkRead).toHaveBeenCalledWith(4);
  });

  it("dismisses unread divider and scrolls to bottom when sending own message while scrolled up", () => {
    const onMarkRead = vi.fn();
    const scrollToMock = vi.fn();

    const initialItems = [
      makeMessage(1, CURRENT_USER_ID),
      makeMessage(2, PARTNER_ID),
      makeMessage(3, PARTNER_ID),
    ];

    const { rerender } = render(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={initialItems}
        initialFirstUnreadSeq={2}
        initialUnreadCount={2}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    expect(screen.getByRole("separator", { name: "Unread messages" })).toBeInTheDocument();

    const scroller = screen.getByTestId("message-feed-scroll");
    setScrollMetrics(scroller, { scrollHeight: 1200, scrollTop: 200, clientHeight: 400 });
    Object.defineProperty(scroller, "scrollTo", { configurable: true, value: scrollToMock });
    fireEvent.scroll(scroller);

    // User sends own message seq 4 while scrolled up.
    setScrollMetrics(scroller, { scrollHeight: 1300, scrollTop: 200, clientHeight: 400 });
    rerender(
      <MessageFeed
        conversationType="dm"
        currentUserId={CURRENT_USER_ID}
        items={[...initialItems, makeMessage(4, CURRENT_USER_ID, "My reply")]}
        initialFirstUnreadSeq={2}
        initialUnreadCount={2}
        onMarkRead={onMarkRead}
        now={NOW}
      />,
    );

    expect(screen.queryByRole("separator", { name: "Unread messages" })).not.toBeInTheDocument();
    expect(screen.queryByTestId("jump-to-latest-button")).not.toBeInTheDocument();
    expect(scrollToMock).toHaveBeenCalledWith({ top: 1300, behavior: "auto" });
    expect(onMarkRead).toHaveBeenCalledWith(4);
  });
});
