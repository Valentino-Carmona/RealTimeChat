import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { UserProfile } from "@/features/accounts/types";
import { ShellSidebar } from "@/features/shell/components/ShellSidebar";
import type { ConversationSummary } from "@/features/shell/conversation-data";

const CURRENT_USER: UserProfile = {
  id: "user-me",
  display_name: "Alice  Vance",
  username: "alice_v",
  email: "alice@example.com",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

function renderSidebar(
  conversations: readonly ConversationSummary[],
  overrides?: {
    hasMoreConversations?: boolean;
    isFetchingNextPage?: boolean;
    onLoadMoreConversations?: () => void;
    viewportMode?: "desktop" | "mobile";
  },
) {
  const onSelectConversation = vi.fn();
  const onSignOut = vi.fn();
  const onLoadMore = overrides?.onLoadMoreConversations ?? vi.fn();

  const view = render(
    <MemoryRouter>
      <ShellSidebar
        user={CURRENT_USER}
        conversations={conversations}
        activeConversationId={null}
        viewportMode={overrides?.viewportMode ?? "desktop"}
        isSigningOut={false}
        onSelectConversation={onSelectConversation}
        onSignOut={onSignOut}
        hasMoreConversations={overrides?.hasMoreConversations}
        isFetchingNextPage={overrides?.isFetchingNextPage}
        onLoadMoreConversations={onLoadMore}
      />
    </MemoryRouter>,
  );

  return { ...view, onSelectConversation, onLoadMore };
}

describe("ShellSidebar rich conversation rows", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders title with preserved spaces, You: prefix strictly for own latest DM, empty preview for 0-message/cleared DM, and 24h activity time", () => {
    const now = new Date();
    const todayIso = new Date(
      now.getFullYear(),
      now.getMonth(),
      now.getDate(),
      14,
      5,
      0,
    ).toISOString();

    const conversations: ConversationSummary[] = [
      {
        id: "dm-own",
        title: "Bob  Martin",
        partnerUsername: "bob_m",
        type: "dm",
        effectiveActivityAt: todayIso,
        lastMessagePreview: "See you at 5",
        lastMessageSenderId: "user-me",
        unreadCount: 0,
      },
      {
        id: "dm-partner",
        title: "Carol Reed",
        partnerUsername: "carol_r",
        type: "dm",
        effectiveActivityAt: todayIso,
        lastMessagePreview: "On my way",
        lastMessageSenderId: "user-carol",
        unreadCount: 1,
      },
      {
        id: "dm-empty",
        title: "Derek Empty",
        partnerUsername: "derek_e",
        type: "dm",
        effectiveActivityAt: todayIso,
        lastMessagePreview: null,
        lastMessageSenderId: null,
        unreadCount: 0,
      },
      {
        id: "grp-seam",
        title: "Design Team",
        type: "group",
        effectiveActivityAt: todayIso,
        lastMessagePreview: "Alice created the group",
        lastMessageSenderId: "user-me",
        unreadCount: 0,
      },
    ];

    renderSidebar(conversations);

    const ownRow = screen.getByRole("button", { name: /Bob Martin/i });
    expect(ownRow.textContent).toContain("Bob  Martin");
    expect(ownRow.textContent).toContain("You: See you at 5");
    expect(ownRow.textContent).toContain("14:05");
    expect(ownRow.querySelector("[aria-label*='unread']")).toBeNull();
    expect(ownRow.className).toContain("min-h-[56px]");
    expect(ownRow.className).toContain("min-w-0");

    const partnerRow = screen.getByRole("button", { name: /Carol Reed/i });
    expect(partnerRow.textContent).toContain("On my way");
    expect(partnerRow.textContent).not.toContain("You: ");
    expect(screen.getByLabelText("1 unread message").textContent).toBe("1");

    const emptyRow = screen.getByRole("button", { name: /Derek Empty/i });
    expect(emptyRow.textContent).toContain("14:05");
    expect(emptyRow.textContent).not.toContain("You: ");
    expect(emptyRow.textContent).not.toContain("@derek_e");

    const groupRow = screen.getByRole("button", { name: /Design Team/i });
    expect(groupRow.textContent).toContain("Alice created the group");
    expect(groupRow.textContent).not.toContain("You: ");
  });

  it("displays exact unread counts up to 99 and caps visually at 99+ with exact aria-label for 100+", () => {
    const conversations: ConversationSummary[] = [
      {
        id: "dm-99",
        title: "Ninety Nine",
        type: "dm",
        unreadCount: 99,
      },
      {
        id: "dm-100",
        title: "One Hundred",
        type: "dm",
        unreadCount: 100,
      },
      {
        id: "dm-142",
        title: "One Forty Two",
        type: "dm",
        unreadCount: 142,
      },
    ];

    renderSidebar(conversations);

    expect(screen.getByLabelText("99 unread messages").textContent).toBe("99");
    expect(screen.getByLabelText("100 unread messages").textContent).toBe("99+");
    expect(screen.getByLabelText("142 unread messages").textContent).toBe("99+");
  });

  it("renders Load more conversations button with 44px target when hasMoreConversations is true", () => {
    const { onLoadMore } = renderSidebar(
      [
        {
          id: "dm-1",
          title: "First User",
          type: "dm",
          unreadCount: 0,
        },
      ],
      {
        hasMoreConversations: true,
        isFetchingNextPage: false,
      },
    );

    const loadMoreBtn = screen.getByRole("button", { name: "Load more conversations" });
    expect(loadMoreBtn.className).toContain("min-h-11");
    fireEvent.click(loadMoreBtn);
    expect(onLoadMore).toHaveBeenCalledTimes(1);
  });

  it("propagates updated display_name on rerender without stale row text", () => {
    const { rerender } = renderSidebar([
      {
        id: "dm-1",
        title: "Old Name",
        type: "dm",
        unreadCount: 0,
      },
    ]);

    expect(screen.getByText("Old Name")).toBeTruthy();

    rerender(
      <MemoryRouter>
        <ShellSidebar
          user={CURRENT_USER}
          conversations={[
            {
              id: "dm-1",
              title: "New  Display",
              type: "dm",
              unreadCount: 0,
            },
          ]}
          activeConversationId={null}
          viewportMode="desktop"
          isSigningOut={false}
          onSelectConversation={vi.fn()}
          onSignOut={vi.fn()}
        />
      </MemoryRouter>,
    );

    expect(screen.queryByText("Old Name")).toBeNull();
    const updatedRow = screen.getByRole("button", { name: /New Display/i });
    expect(updatedRow.textContent).toContain("New  Display");
  });

  it("triggers onLoadMoreConversations via IntersectionObserver sentinel when intersecting", () => {
    const callbackRef: {
      current: ((entries: Array<{ isIntersecting: boolean }>) => void) | null;
    } = { current: null };
    const disconnect = vi.fn();
    const observe = vi.fn();
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(cb: (entries: Array<{ isIntersecting: boolean }>) => void) {
          callbackRef.current = cb;
        }
        observe = observe;
        disconnect = disconnect;
      },
    );

    const { onLoadMore, unmount } = renderSidebar(
      [{ id: "dm-1", title: "Alpha", type: "dm", unreadCount: 0 }],
      { hasMoreConversations: true, isFetchingNextPage: false },
    );

    expect(observe).toHaveBeenCalledTimes(1);
    callbackRef.current?.([{ isIntersecting: false }]);
    expect(onLoadMore).not.toHaveBeenCalled();
    callbackRef.current?.([{ isIntersecting: true }]);
    expect(onLoadMore).toHaveBeenCalledTimes(1);
    unmount();
    expect(disconnect).toHaveBeenCalledTimes(1);
    vi.unstubAllGlobals();
  });

  it("omits You: prefix when own latest DM message is deleted while keeping it on non-deleted own messages", () => {
    const conversations: ConversationSummary[] = [
      {
        id: "dm-own-deleted",
        title: "Deleted Thread",
        partnerUsername: "del_user",
        type: "dm",
        lastMessagePreview: "This message was deleted",
        lastMessageSenderId: "user-me",
        lastMessageIsDeleted: true,
        unreadCount: 0,
      },
      {
        id: "dm-own-active",
        title: "Active Thread",
        partnerUsername: "act_user",
        type: "dm",
        lastMessagePreview: "Still here",
        lastMessageSenderId: "user-me",
        lastMessageIsDeleted: false,
        unreadCount: 0,
      },
    ];

    renderSidebar(conversations);

    const deletedRow = screen.getByRole("button", { name: /Deleted Thread/i });
    expect(deletedRow.textContent).toContain("This message was deleted");
    expect(deletedRow.textContent).not.toContain("You: ");

    const activeRow = screen.getByRole("button", { name: /Active Thread/i });
    expect(activeRow.textContent).toContain("You: Still here");
  });
});
