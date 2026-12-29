import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { Route, Routes, MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CreateGroupModal } from "@/features/conversations/components/CreateGroupModal";
import { AppShell } from "@/features/shell/AppShell";
import { ShellSidebar } from "@/features/shell/components/ShellSidebar";
import {
  ConversationDataProvider,
  type ConversationSummary,
} from "@/features/shell/conversation-data";
import { useAuthStore } from "@/lib/auth-store";

const CURRENT_USER = {
  id: "u-creator",
  email: "elena@example.com",
  username: "elena",
  display_name: "Elena",
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-20T10:00:00Z",
};

function mockJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return {
    queryClient,
    ...render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>{ui}</MemoryRouter>
      </QueryClientProvider>,
    ),
  };
}

describe("CreateGroupModal", () => {
  beforeEach(() => {
    useAuthStore.setState({
      user: CURRENT_USER,
      accessToken: "test-token",
      status: "authenticated",
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    useAuthStore.getState().reset();
  });

  it("shows live Unicode counters and validates name, description, and participant bounds", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const onCreated = vi.fn();

    renderWithProviders(
      <CreateGroupModal open onClose={onClose} onCreated={onCreated} />,
    );

    expect(screen.getByRole("dialog", { name: "New group" })).toBeTruthy();
    expect(screen.getByText("0 / 100")).toBeTruthy();
    expect(screen.getByText("0 / 500")).toBeTruthy();
    expect(screen.getByText("1 / 100 members")).toBeTruthy();

    // Submit empty form -> shows name and participant errors
    await user.click(screen.getByRole("button", { name: "Create group" }));
    expect(
      screen.getByText("Group name must be between 1 and 100 characters."),
    ).toBeTruthy();
    expect(
      screen.getByText("A group requires between 2 and 100 participants."),
    ).toBeTruthy();

    // Enter valid name (101 chars triggers error)
    const nameInput = screen.getByLabelText("Group name");
    fireEvent.change(nameInput, { target: { value: "A".repeat(101) } });
    expect(screen.getByText("101 / 100")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Create group" }));
    expect(
      screen.getByText("Group name must be between 1 and 100 characters."),
    ).toBeTruthy();

    // Enter 501-char description triggers error
    fireEvent.change(nameInput, { target: { value: "Study Group" } });
    const descInput = screen.getByLabelText("Description (optional)");
    fireEvent.change(descInput, { target: { value: "D".repeat(501) } });
    expect(screen.getByText("501 / 500")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Create group" }));
    expect(
      screen.getByText("Group description must be at most 500 characters."),
    ).toBeTruthy();
    expect(onCreated).not.toHaveBeenCalled();
  });

  it("searches users, prevents self and duplicate selection, and submits 201 creation", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const onCreated = vi.fn();
    const createdGroupResponse = {
      conversation: {
        id: "grp-1",
        type: "group",
        title: "Algorithms",
        partner: null,
        created_at: "2026-12-29T10:00:00Z",
        last_message_at: "2026-12-29T10:00:00Z",
        effective_activity_at: "2026-12-29T10:00:00Z",
        last_message_preview: "Elena created the group",
        last_message_sender_id: CURRENT_USER.id,
        last_message_sender_display_name: CURRENT_USER.display_name,
        last_message_kind: "system_notice",
        unread_count: 0,
        first_unread_seq: null,
        last_read_seq: null,
        is_hidden: false,
        is_blocked_by_me: false,
        last_message_is_deleted: false,
        can_modify_messages: true,
        group_description: "Weekly prep",
        active_member_count: 2,
        viewer_role: "admin",
      },
      group: {
        id: "grp-1",
        name: "Algorithms",
        description: "Weekly prep",
        created_at: "2026-12-29T10:00:00Z",
        active_member_count: 2,
        max_members: 100,
        viewer_role: "admin",
        members: [],
      },
      system_notice: {
        id: "n-1",
        seq: 1,
        conversation_id: "grp-1",
        kind: "system_notice",
        system_notice_type: "group_created",
        sender_id: CURRENT_USER.id,
        sender_display_name: CURRENT_USER.display_name,
        body: "Elena created the group",
        created_at: "2026-12-29T10:00:00Z",
      },
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/users/search")) {
        return mockJsonResponse({
          items: [
            { id: CURRENT_USER.id, display_name: "Elena", username: "elena" },
            { id: "u-marco", display_name: "Marco", username: "marco" },
          ],
        });
      }
      if (url.includes("/api/v1/conversations/groups") && init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        expect(body).toEqual({
          name: "Algorithms",
          description: "Weekly prep",
          member_ids: ["u-marco"],
        });
        return mockJsonResponse(createdGroupResponse, 201);
      }
      return mockJsonResponse({}, 404);
    });

    renderWithProviders(
      <CreateGroupModal open onClose={onClose} onCreated={onCreated} />,
    );

    await user.type(screen.getByLabelText("Group name"), "Algorithms");
    await user.type(screen.getByLabelText("Description (optional)"), "Weekly prep");
    await user.type(screen.getByLabelText("Add participants"), "mar");

    // Wait for search results; creator (Elena) should not be selectable
    const resultsList = await screen.findByRole("listbox", { name: "Search results" });
    expect(within(resultsList).queryByText("Elena")).toBeNull();

    const marcoBtn = within(resultsList).getByRole("button", { name: /Marco/i }) as HTMLButtonElement;
    await user.click(marcoBtn);
    expect(screen.getByText("2 / 100 members")).toBeTruthy();
    // Already-selected user button becomes disabled / selected
    expect(marcoBtn.disabled).toBe(true);

    await user.click(screen.getByRole("button", { name: "Create group" }));

    await waitFor(() => {
      expect(onCreated).toHaveBeenCalledWith(createdGroupResponse.conversation);
    });
    expect(onClose).toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalled();
  });

  it("preserves form inputs and shows honest error banner on server failure", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/users/search")) {
        return mockJsonResponse({
          items: [{ id: "u-alice", display_name: "Alice", username: "alice" }],
        });
      }
      if (url.includes("/api/v1/conversations/groups") && init?.method === "POST") {
        return mockJsonResponse(
          {
            error: {
              code: "group_member_not_allowed",
              message: "Some selected users cannot be added to this group.",
            },
          },
          403,
        );
      }
      return mockJsonResponse({}, 404);
    });

    const onCreated = vi.fn();
    renderWithProviders(
      <CreateGroupModal open onClose={vi.fn()} onCreated={onCreated} />,
    );

    const nameInput = screen.getByLabelText("Group name") as HTMLInputElement;
    await user.type(nameInput, "Team Alpha");
    await user.type(screen.getByLabelText("Add participants"), "ali");
    const aliceBtn = await screen.findByRole("button", { name: /Alice/i });
    await user.click(aliceBtn);
    await user.click(screen.getByRole("button", { name: "Create group" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Some selected users cannot be added to this group.");
    expect(alert.textContent?.toLowerCase()).not.toContain("alice");
    expect(alert.textContent?.toLowerCase()).not.toContain("block");
    expect(nameInput.value).toBe("Team Alpha");
    expect(screen.getByText("2 / 100 members")).toBeTruthy();
    expect(onCreated).not.toHaveBeenCalled();
  });

  it("never discloses block details on 403 group_member_not_allowed even with unexpected server text", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/users/search")) {
        return mockJsonResponse({
          items: [{ id: "u-alice", display_name: "Alice", username: "alice" }],
        });
      }
      if (url.includes("/api/v1/conversations/groups") && init?.method === "POST") {
        return mockJsonResponse(
          {
            error: {
              code: "group_member_not_allowed",
              message: "Alice blocked you",
            },
          },
          403,
        );
      }
      return mockJsonResponse({}, 404);
    });

    renderWithProviders(
      <CreateGroupModal open onClose={vi.fn()} onCreated={vi.fn()} />,
    );

    const nameInput = screen.getByLabelText("Group name") as HTMLInputElement;
    await user.type(nameInput, "Discreet Group");
    await user.type(screen.getByLabelText("Add participants"), "ali");
    await user.click(await screen.findByRole("button", { name: /Alice/i }));
    await user.click(screen.getByRole("button", { name: "Create group" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("Some selected users cannot be added to this group.");
    expect(alert.textContent?.toLowerCase()).not.toContain("alice");
    expect(alert.textContent?.toLowerCase()).not.toContain("block");
    expect(nameInput.value).toBe("Discreet Group");
  });

  it("dismisses on Escape and restores focus to trigger ref", async () => {
    const user = userEvent.setup();
    const triggerRef = createRef<HTMLButtonElement>();
    const onClose = vi.fn();

    const { rerender } = renderWithProviders(
      <>
        <button ref={triggerRef} type="button">
          New group
        </button>
        <CreateGroupModal
          open
          restoreFocusRef={triggerRef}
          onClose={onClose}
          onCreated={vi.fn()}
        />
      </>,
    );

    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);

    rerender(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <button ref={triggerRef} type="button">
            New group
          </button>
          <CreateGroupModal
            open={false}
            restoreFocusRef={triggerRef}
            onClose={onClose}
            onCreated={vi.fn()}
          />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(document.activeElement).toBe(triggerRef.current);
  });
});

describe("ShellSidebar group entry point and previews", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders New group button and formats group previews per WhatsApp anatomy", () => {
    const onOpenCreateGroup = vi.fn();
    const conversations: ConversationSummary[] = [
      {
        id: "g-own",
        type: "group",
        title: "Group Own",
        lastMessageKind: "user_message",
        lastMessageSenderId: CURRENT_USER.id,
        lastMessageSenderDisplayName: "Elena",
        lastMessagePreview: "On my way",
        lastMessageIsDeleted: false,
      },
      {
        id: "g-other",
        type: "group",
        title: "Group Other",
        lastMessageKind: "user_message",
        lastMessageSenderId: "u-marco",
        lastMessageSenderDisplayName: "Marco",
        lastMessagePreview: "See you soon",
        lastMessageIsDeleted: false,
      },
      {
        id: "g-deleted",
        type: "group",
        title: "Group Deleted",
        lastMessageKind: "user_message",
        lastMessageSenderId: "u-marco",
        lastMessageSenderDisplayName: "Marco",
        lastMessagePreview: "This message was deleted",
        lastMessageIsDeleted: true,
      },
      {
        id: "g-notice",
        type: "group",
        title: "Group Notice",
        lastMessageKind: "system_notice",
        lastMessageSenderId: CURRENT_USER.id,
        lastMessageSenderDisplayName: "Elena",
        lastMessagePreview: "Elena created the group",
        lastMessageIsDeleted: false,
      },
    ];

    renderWithProviders(
      <ShellSidebar
        user={CURRENT_USER}
        conversations={conversations}
        activeConversationId={null}
        viewportMode="desktop"
        isSigningOut={false}
        onSelectConversation={vi.fn()}
        onSignOut={vi.fn()}
        onOpenCreateGroup={onOpenCreateGroup}
      />,
    );

    const newGroupBtn = screen.getByRole("button", { name: "New group" });
    expect(newGroupBtn).toBeTruthy();
    fireEvent.click(newGroupBtn);
    expect(onOpenCreateGroup).toHaveBeenCalledTimes(1);

    expect(screen.getByText("You: On my way")).toBeTruthy();
    expect(screen.getByText("Marco: See you soon")).toBeTruthy();
    expect(screen.getByText("This message was deleted")).toBeTruthy();
    expect(screen.getByText("Elena created the group")).toBeTruthy();
  });
});

describe("AppShell shared group continuity under blocks", () => {
  beforeEach(() => {
    useAuthStore.setState({
      user: CURRENT_USER,
      accessToken: "test-token",
      status: "authenticated",
    });
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches:
        query === "(min-width: 768px)" || query === "(hover: hover) and (pointer: fine)",
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(() => true),
    }));
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    useAuthStore.getState().reset();
  });

  it("never renders BlockedComposerNotice and keeps reply/composer active for group conversations", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/messages")) {
        return mockJsonResponse({
          items: [
            {
              id: "msg-1",
              seq: 1,
              conversation_id: "grp-shared",
              kind: "user_message",
              system_notice_type: null,
              sender_id: "u-blocked",
              sender_display_name: "Marco",
              body: "Hello from shared group",
              created_at: new Date().toISOString(),
              edited_at: null,
              is_deleted: false,
              deleted_at: null,
              quoted_message: null,
            },
          ],
          has_more: false,
          next_before_cursor: null,
        });
      }
      return mockJsonResponse({}, 404);
    });

    const sharedGroup: ConversationSummary = {
      id: "grp-shared",
      type: "group",
      title: "Shared Group",
      isBlockedByMe: true,
      canModifyMessages: true,
      activeMemberCount: 2,
      viewerRole: "admin",
    };

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <QueryClientProvider client={qc}>
        <ConversationDataProvider value={[sharedGroup]}>
          <MemoryRouter initialEntries={["/conversations/grp-shared"]}>
            <Routes>
              <Route path="/conversations/:conversationId" element={<AppShell />} />
            </Routes>
          </MemoryRouter>
        </ConversationDataProvider>
      </QueryClientProvider>,
    );

    await screen.findByText("Hello from shared group");
    expect(screen.queryByRole("button", { name: "Unblock" })).toBeNull();
    expect(screen.queryByText(/You blocked/i)).toBeNull();
    expect(screen.getByRole("button", { name: "Send" })).toBeTruthy();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Message actions" }));
    expect(await screen.findByRole("menuitem", { name: "Reply" })).toBeTruthy();
  });
});
