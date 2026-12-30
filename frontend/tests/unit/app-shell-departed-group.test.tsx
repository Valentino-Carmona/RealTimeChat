import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  flattenConversationPages,
  getConversationsFilterKey,
  toConversationSummary,
  useConversationsInfiniteQuery,
} from "@/features/conversations/api";
import type { ConversationListResponse } from "@/features/conversations/types";
import { getMessagesQueryKey } from "@/features/messaging/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import { AppShell } from "@/features/shell/AppShell";
import { ConversationDataProvider } from "@/features/shell/conversation-data";
import { useAuthStore } from "@/lib/auth-store";

const apiRequestMock = vi.fn();

vi.mock("@/lib/api-client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api-client")>();
  return {
    ...actual,
    apiRequest: (...args: unknown[]) => apiRequestMock(...args),
  };
});

function seedAuthenticatedUser() {
  useAuthStore.setState({
    status: "authenticated",
    accessToken: "test-token",
    user: {
      id: "user-bob",
      display_name: "Bob",
      username: "bob",
      email: "bob@example.com",
      created_at: "2026-12-27T00:00:00Z",
      updated_at: "2026-12-27T00:00:00Z",
    },
  });
}

function makeConversationList(): ConversationListResponse {
  return {
    items: [
      {
        id: "grp-departed",
        type: "group",
        title: "Frozen Alpha Group",
        partner: null,
        created_at: "2026-12-27T10:00:00Z",
        last_message_at: "2026-12-27T11:00:00Z",
        effective_activity_at: "2026-12-27T11:00:00Z",
        last_message_preview: "Bob left",
        last_message_sender_id: "user-bob",
        last_message_sender_display_name: "Bob",
        last_message_kind: "system_notice",
        unread_count: 1,
        first_unread_seq: 2,
        last_read_seq: 1,
        is_hidden: false,
        is_blocked_by_me: false,
        can_modify_messages: false,
        group_description: null,
        active_member_count: null,
        viewer_role: null,
        membership_status: "left",
      },
      {
        id: "grp-active",
        type: "group",
        title: "Active Beta Group",
        partner: null,
        created_at: "2026-12-27T09:00:00Z",
        last_message_at: "2026-12-27T10:30:00Z",
        effective_activity_at: "2026-12-27T10:30:00Z",
        last_message_preview: "Hello team",
        last_message_sender_id: "user-alice",
        last_message_sender_display_name: "Alice",
        last_message_kind: "user_message",
        unread_count: 0,
        first_unread_seq: null,
        last_read_seq: 1,
        is_hidden: false,
        is_blocked_by_me: false,
        can_modify_messages: true,
        group_description: "Active desc",
        active_member_count: 3,
        viewer_role: "member",
        membership_status: "active",
      },
    ],
    has_more: false,
    next_cursor: null,
  };
}

function ShellHarness() {
  const query = useConversationsInfiniteQuery("all");
  const summaries = flattenConversationPages(query.data).map(toConversationSummary);
  return (
    <ConversationDataProvider value={summaries}>
      <AppShell />
    </ConversationDataProvider>
  );
}

function renderShell(initialPath = "/conversations/grp-departed") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  });

  queryClient.setQueryData(getConversationsFilterKey("all"), {
    pages: [makeConversationList()],
    pageParams: [undefined],
  });

  queryClient.setQueryData(getMessagesQueryKey("grp-departed"), {
    pages: [
      {
        items: [
          {
            id: "msg-1",
            seq: 1,
            conversation_id: "grp-departed",
            sender_id: "user-bob",
            sender_display_name: "Bob",
            body: "My own pre-departure message",
            created_at: new Date().toISOString(),
            edited_at: null,
            is_deleted: false,
            deleted_at: null,
            kind: "user_message",
            quoted_message: null,
          },
          {
            id: "msg-2",
            seq: 2,
            conversation_id: "grp-departed",
            sender_id: "user-bob",
            sender_display_name: "Bob",
            body: "Bob left",
            created_at: new Date().toISOString(),
            edited_at: null,
            is_deleted: false,
            deleted_at: null,
            kind: "system_notice",
            system_notice_type: "member_left",
            quoted_message: null,
          },
        ],
        has_more: false,
        next_cursor: null,
      },
    ],
    pageParams: [undefined],
  });

  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/" element={<ShellHarness />} />
          <Route path="/conversations/:conversationId" element={<ShellHarness />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

  return { ...view, queryClient };
}

describe("AppShell departed group read-only mode and sidebar removal", () => {
  beforeEach(() => {
    apiRequestMock.mockReset();
    useDraftStore.getState().clearAllDrafts();
    useRealtimeControlStore.getState().reset();
    seedAuthenticatedUser();
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1280 });
  });

  afterEach(() => {
    cleanup();
  });

  it("renders static non-interactive frozen header without member count, replaces composer, and hides message actions", () => {
    renderShell("/conversations/grp-departed");

    const main = screen.getByRole("main", { name: "Active conversation" });
    const heading = within(main).getByRole("heading", { level: 1, name: "Frozen Alpha Group" });
    expect(within(heading).queryByRole("button")).toBeNull();
    const header = heading.closest("header")!;
    expect(within(header).queryByText(/member/i)).toBeNull();

    expect(
      within(main).getByRole("region", { name: "Departed group notice" }),
    ).toBeTruthy();
    expect(
      within(main).getByText("You are no longer a member of this group."),
    ).toBeTruthy();
    expect(within(main).queryByRole("textbox")).toBeNull();

    // No Edit/Delete/Reply actions exposed on pre-departure message
    expect(within(main).queryByRole("button", { name: /message actions/i })).toBeNull();
  });

  it("shows Remove from sidebar menu strictly on departed group rows, confirms, and closes cleanly without unavailable notice", async () => {
    apiRequestMock.mockImplementation((path: string, opts?: { method?: string }) => {
      if (path === "/api/v1/conversations/grp-departed/remove-from-sidebar" && opts?.method === "POST") {
        return Promise.resolve({ conversation_id: "grp-departed", removed: true });
      }
      return Promise.resolve({});
    });

    renderShell("/conversations/grp-departed");

    // Active group row has NO sidebar action menu
    expect(
      screen.queryByRole("button", { name: "Conversation actions for Active Beta Group" }),
    ).toBeNull();

    // Departed group row HAS sidebar action menu with Remove from sidebar
    const menuTrigger = screen.getByRole("button", {
      name: "Conversation actions for Frozen Alpha Group",
    });
    fireEvent.click(menuTrigger);
    const removeItem = await screen.findByRole("menuitem", { name: "Remove from sidebar" });
    fireEvent.click(removeItem);

    const dialog = await screen.findByRole("alertdialog", {
      name: "Remove group from sidebar?",
    });
    expect(
      within(dialog).getByText(/permanently discarded if you are added back later/i),
    ).toBeTruthy();

    // Confirm removal
    const confirmBtn = within(dialog).getByRole("button", { name: "Remove from sidebar" });
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(apiRequestMock).toHaveBeenCalledWith(
        "/api/v1/conversations/grp-departed/remove-from-sidebar",
        expect.objectContaining({ method: "POST" }),
      );
    });

    await waitFor(() => {
      expect(screen.queryByRole("main", { name: "Active conversation" })).toBeNull();
    });

    // No spurious unavailable notice
    expect(screen.queryByText("That conversation is not available.")).toBeNull();
  });

  it("closes GroupDetailsDrawer when realtime groupDrawerCloseHandler fires", async () => {
    apiRequestMock.mockImplementation((path: string) => {
      if (path === "/api/v1/conversations/grp-active/group") {
        return Promise.resolve({
          id: "grp-active",
          name: "Active Beta Group",
          description: "Active desc",
          created_at: "2026-12-27T09:00:00Z",
          active_member_count: 3,
          max_members: 100,
          viewer_role: "member",
          members: [
            {
              id: "user-bob",
              display_name: "Bob",
              username: "bob",
              role: "member",
              joined_at: "2026-12-27T09:00:00Z",
            },
          ],
        });
      }
      return Promise.resolve({});
    });

    renderShell("/conversations/grp-active");

    const openDetailsBtn = screen.getByRole("button", {
      name: "Open group details for Active Beta Group",
    });
    fireEvent.click(openDetailsBtn);

    expect(await screen.findByRole("dialog", { name: /group details/i })).toBeTruthy();

    act(() => {
      useRealtimeControlStore.getState().notifyGroupDrawerClose("grp-active");
    });

    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: /group details/i })).toBeNull();
    });
  });
});
