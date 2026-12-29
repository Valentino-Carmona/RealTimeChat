import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CONVERSATIONS_QUERY_KEY, GROUP_DETAIL_QUERY_KEY } from "@/features/conversations/api";
import { AddGroupMembersView } from "@/features/conversations/components/AddGroupMembersView";
import { EditGroupForm } from "@/features/conversations/components/EditGroupForm";
import { GroupDetailsDrawer } from "@/features/conversations/components/GroupDetailsDrawer";
import type { ConversationSummaryResponse, GroupDetailResponse } from "@/features/conversations/types";
import { useDraftStore } from "@/features/messaging/draft-store";
import { ConversationPanel } from "@/features/shell/components/ConversationPanel";
import type { ConversationSummary } from "@/features/shell/conversation-data";
import { useAuthStore } from "@/lib/auth-store";

const ADMIN_USER = {
  id: "u-admin",
  email: "elena@example.com",
  username: "elena",
  display_name: "Elena",
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-20T10:00:00Z",
};

function makeGroup(overrides: Partial<GroupDetailResponse> = {}): GroupDetailResponse {
  return {
    id: "grp-1",
    name: "Study Group",
    description: "Weekly prep",
    created_at: "2026-12-29T10:00:00Z",
    active_member_count: 2,
    max_members: 100,
    viewer_role: "admin",
    members: [
      {
        id: "u-admin",
        display_name: "Elena",
        username: "elena",
        role: "admin",
        joined_at: "2026-12-29T10:00:00Z",
      },
      {
        id: "u-marco",
        display_name: "Marco",
        username: "marco",
        role: "member",
        joined_at: "2026-12-29T10:00:00Z",
      },
    ],
    ...overrides,
  };
}

function mockJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderWithProviders(ui: React.ReactElement, queryClient?: QueryClient) {
  const qc =
    queryClient ??
    new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
  return {
    queryClient: qc,
    ...render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>{ui}</MemoryRouter>
      </QueryClientProvider>,
    ),
  };
}

describe("AddGroupMembersView", () => {
  beforeEach(() => {
    useAuthStore.setState({
      user: ADMIN_USER,
      accessToken: "test-token",
      status: "authenticated",
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    useAuthStore.getState().reset();
  });

  it("renders nothing for a Regular Member", () => {
    const onCancel = vi.fn();
    const onAdded = vi.fn();
    const { container } = renderWithProviders(
      <AddGroupMembersView
        group={makeGroup({ viewer_role: "member" })}
        onCancel={onCancel}
        onAdded={onAdded}
      />,
    );
    expect(container.textContent).toBe("");
    expect(screen.queryByRole("button", { name: "Add selected" })).toBeNull();
  });

  it("shows remaining capacity and disables selection when group is at 100 members", () => {
    const onCancel = vi.fn();
    const onAdded = vi.fn();
    renderWithProviders(
      <AddGroupMembersView
        group={makeGroup({ active_member_count: 100, max_members: 100 })}
        onCancel={onCancel}
        onAdded={onAdded}
      />,
    );

    expect(
      screen.getByText("This group has reached its 100-member limit."),
    ).toBeTruthy();
    const addButton = screen.getByRole("button", { name: "Add selected" }) as HTMLButtonElement;
    expect(addButton.disabled).toBe(true);
    const searchInput = screen.getByLabelText("Search users to add") as HTMLInputElement;
    expect(searchInput.disabled).toBe(true);
  });

  it("marks already-active members as non-selectable and submits 200 updating group cache", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const onAdded = vi.fn();
    const group = makeGroup({ active_member_count: 2 });
    const updatedGroup: GroupDetailResponse = {
      ...group,
      active_member_count: 3,
      members: [
        ...group.members,
        {
          id: "u-lucia",
          display_name: "Lucia",
          username: "lucia",
          role: "member",
          joined_at: "2026-12-29T10:05:00Z",
        },
      ],
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/users/search")) {
        return mockJsonResponse({
          items: [
            { id: "u-marco", display_name: "Marco", username: "marco" },
            { id: "u-lucia", display_name: "Lucia", username: "lucia" },
          ],
        });
      }
      if (url.endsWith("/api/v1/conversations/grp-1/members") && init?.method === "POST") {
        return mockJsonResponse({
          group: updatedGroup,
          added_members: [
            {
              id: "u-lucia",
              display_name: "Lucia",
              username: "lucia",
              role: "member",
              joined_at: "2026-12-29T10:05:00Z",
            },
          ],
          system_notices: [],
        });
      }
      return mockJsonResponse({}, 404);
    });

    const qc = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    qc.setQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"], group);

    renderWithProviders(
      <AddGroupMembersView group={group} onCancel={onCancel} onAdded={onAdded} />,
      qc,
    );

    expect(screen.getByText("You can add up to 98 more members.")).toBeTruthy();

    await user.type(screen.getByLabelText("Search users to add"), "a");
    const marcoBtn = (await screen.findByRole("button", { name: /Marco/i })) as HTMLButtonElement;
    expect(marcoBtn.disabled).toBe(true);
    expect(screen.getByText("Already in group")).toBeTruthy();

    const luciaBtn = screen.getByRole("button", { name: /Lucia/i });
    await user.click(luciaBtn);
    await user.click(screen.getByRole("button", { name: "Add selected" }));

    await waitFor(() => {
      expect(onAdded).toHaveBeenCalledTimes(1);
    });
    expect(onAdded).toHaveBeenCalledWith(updatedGroup);
    expect(qc.getQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"])).toEqual(updatedGroup);
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/conversations/grp-1/members"),
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ user_ids: ["u-lucia"] }),
      }),
    );
  });

  it("enforces remaining capacity limit before submit and preserves state on error", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const onAdded = vi.fn();
    const group = makeGroup({ active_member_count: 99, max_members: 100 });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/users/search")) {
        return mockJsonResponse({
          items: [
            { id: "u-lucia", display_name: "Lucia", username: "lucia" },
            { id: "u-tomas", display_name: "Tomas", username: "tomas" },
          ],
        });
      }
      if (url.endsWith("/api/v1/conversations/grp-1/members") && init?.method === "POST") {
        return mockJsonResponse(
          {
            error: {
              code: "group_member_limit_reached",
              message: "This group has reached its 100-member limit.",
            },
          },
          409,
        );
      }
      return mockJsonResponse({}, 404);
    });

    renderWithProviders(
      <AddGroupMembersView group={group} onCancel={onCancel} onAdded={onAdded} />,
    );

    expect(screen.getByText("You can add up to 1 more member.")).toBeTruthy();

    await user.type(screen.getByLabelText("Search users to add"), "u");
    await user.click(await screen.findByRole("button", { name: /Lucia/i }));
    await user.click(screen.getByRole("button", { name: /Tomas/i }));

    // Selecting 2 when only 1 slot remains shows the cap message and disables submit
    expect(screen.getByText("This group has reached its 100-member limit.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Add selected" }) as HTMLButtonElement).disabled).toBe(
      true,
    );

    // Removing one re-enables submit; server 409 error displays in alert and preserves selection
    await user.click(screen.getByRole("button", { name: "Remove Tomas" }));
    const submitBtn = screen.getByRole("button", { name: "Add selected" }) as HTMLButtonElement;
    expect(submitBtn.disabled).toBe(false);
    await user.click(submitBtn);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("This group has reached its 100-member limit.");
    expect(screen.getByRole("button", { name: "Remove Lucia" })).toBeTruthy();
    expect(onAdded).not.toHaveBeenCalled();
  });

  it("shows discreet neutral refusal banner on 403 group_member_not_allowed without revealing the blocker", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const onAdded = vi.fn();
    const group = makeGroup();

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/users/search")) {
        return mockJsonResponse({
          items: [
            { id: "u-alice", display_name: "Alice", username: "alice" },
            { id: "u-carol", display_name: "Carol", username: "carol" },
          ],
        });
      }
      if (url.endsWith("/api/v1/conversations/grp-1/members") && init?.method === "POST") {
        return mockJsonResponse(
          {
            error: {
              code: "group_member_not_allowed",
              message: "Alice has blocked you",
            },
          },
          403,
        );
      }
      return mockJsonResponse({}, 404);
    });

    renderWithProviders(
      <AddGroupMembersView group={group} onCancel={onCancel} onAdded={onAdded} />,
    );

    await user.type(screen.getByLabelText("Search users to add"), "a");
    await user.click(await screen.findByRole("button", { name: /Alice/i }));
    await user.click(screen.getByRole("button", { name: /Carol/i }));
    await user.click(screen.getByRole("button", { name: "Add selected" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("Some selected users cannot be added to this group.");
    expect(alert.textContent?.toLowerCase()).not.toContain("alice");
    expect(alert.textContent?.toLowerCase()).not.toContain("block");
    expect(screen.getByRole("button", { name: "Remove Alice" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove Carol" })).toBeTruthy();
    expect(onAdded).not.toHaveBeenCalled();
  });
});

describe("EditGroupForm", () => {
  beforeEach(() => {
    useAuthStore.setState({
      user: ADMIN_USER,
      accessToken: "test-token",
      status: "authenticated",
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    useAuthStore.getState().reset();
  });

  it("renders nothing for a Regular Member", () => {
    const { container } = renderWithProviders(
      <EditGroupForm
        group={makeGroup({ viewer_role: "member" })}
        onCancel={vi.fn()}
        onSaved={vi.fn()}
      />,
    );
    expect(container.textContent).toBe("");
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
  });

  it("pre-populates values and shows live Unicode code-point counters", () => {
    renderWithProviders(
      <EditGroupForm
        group={makeGroup({ name: "Study Group", description: "Weekly prep" })}
        onCancel={vi.fn()}
        onSaved={vi.fn()}
      />,
    );

    const nameInput = screen.getByLabelText("Group name") as HTMLInputElement;
    const descInput = screen.getByLabelText("Description (optional)") as HTMLTextAreaElement;
    expect(nameInput.value).toBe("Study Group");
    expect(descInput.value).toBe("Weekly prep");
    expect(screen.getByText("11 / 100")).toBeTruthy();
    expect(screen.getByText("11 / 500")).toBeTruthy();
  });

  it("rejects invalid name and description client-side without calling fetch", async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    const fetchMock = vi.spyOn(globalThis, "fetch");

    renderWithProviders(
      <EditGroupForm
        group={makeGroup({ name: "Study Group", description: "Weekly prep" })}
        onCancel={vi.fn()}
        onSaved={onSaved}
      />,
    );

    const nameInput = screen.getByLabelText("Group name") as HTMLInputElement;
    const descInput = screen.getByLabelText("Description (optional)") as HTMLTextAreaElement;

    // Empty/whitespace name
    await user.clear(nameInput);
    await user.type(nameInput, "   ");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByText("Group name must be between 1 and 100 characters.")).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();

    // Name > 100 chars
    fireEvent.change(nameInput, { target: { value: "A".repeat(101) } });
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByText("Group name must be between 1 and 100 characters.")).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();

    // Valid name, description > 500 chars
    fireEvent.change(nameInput, { target: { value: "Valid Group" } });
    fireEvent.change(descInput, { target: { value: "D".repeat(501) } });
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByText("Group description must be at most 500 characters.")).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(onSaved).not.toHaveBeenCalled();
  });

  it("dismisses on Cancel button and Escape key without submitting", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const fetchMock = vi.spyOn(globalThis, "fetch");

    renderWithProviders(
      <EditGroupForm
        group={makeGroup()}
        onCancel={onCancel}
        onSaved={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);

    const nameInput = screen.getByLabelText("Group name");
    nameInput.focus();
    await user.keyboard("{Escape}");
    expect(onCancel).toHaveBeenCalledTimes(2);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("saves renamed group and cleared description, updating group-detail and conversation caches", async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    const group = makeGroup({ name: "Study Group", description: "Old desc" });
    const updatedGroup: GroupDetailResponse = {
      ...group,
      name: "Algorithms Study",
      description: null,
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/conversations/grp-1/group") && init?.method === "PATCH") {
        return mockJsonResponse({
          group: updatedGroup,
          renamed: true,
          description_changed: true,
          system_notice: {
            id: "n-2",
            seq: 2,
            conversation_id: "grp-1",
            kind: "system_notice",
            system_notice_type: "group_renamed",
            sender_id: "u-admin",
            sender_display_name: "Elena",
            body: "Elena renamed the group to Algorithms Study",
            created_at: "2026-12-29T10:10:00Z",
          },
        });
      }
      return mockJsonResponse({}, 404);
    });

    const qc = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    qc.setQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"], group);
    qc.setQueryData([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [
        {
          id: "grp-1",
          type: "group",
          title: "Study Group",
          partner: null,
          created_at: "2026-12-29T10:00:00Z",
          last_message_at: "2026-12-29T10:00:00Z",
          effective_activity_at: "2026-12-29T10:00:00Z",
          group_description: "Old desc",
        },
      ],
      has_more: false,
      next_cursor: null,
    });

    renderWithProviders(
      <EditGroupForm group={group} onCancel={vi.fn()} onSaved={onSaved} />,
      qc,
    );

    const nameInput = screen.getByLabelText("Group name");
    const descInput = screen.getByLabelText("Description (optional)");
    await user.clear(nameInput);
    await user.type(nameInput, "Algorithms Study");
    await user.clear(descInput);
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(onSaved).toHaveBeenCalledTimes(1);
    });
    expect(onSaved).toHaveBeenCalledWith(updatedGroup);
    expect(qc.getQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"])).toEqual(updatedGroup);
    const cachedList = qc.getQueryData<{ items: Array<{ title: string; group_description: string | null }> }>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(cachedList?.items[0]?.title).toBe("Algorithms Study");
    expect(cachedList?.items[0]?.group_description).toBeNull();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/conversations/grp-1/group"),
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ name: "Algorithms Study", description: null }),
      }),
    );
  });

  it("shows honest alert error and preserves inputs on server failure", async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      mockJsonResponse(
        {
          error: {
            code: "group_admin_required",
            message: "Only group Admins can perform this action.",
          },
        },
        403,
      ),
    );

    renderWithProviders(
      <EditGroupForm group={makeGroup()} onCancel={vi.fn()} onSaved={onSaved} />,
    );

    const nameInput = screen.getByLabelText("Group name") as HTMLInputElement;
    await user.clear(nameInput);
    await user.type(nameInput, "Attempted Rename");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Only group Admins can perform this action.");
    expect(nameInput.value).toBe("Attempted Rename");
    expect(onSaved).not.toHaveBeenCalled();
  });
});

function makeGroupConversation(
  overrides: Partial<ConversationSummary> = {},
): ConversationSummary {
  return {
    id: "grp-1",
    title: "Study Group",
    type: "group",
    effectiveActivityAt: "2026-12-29T10:00:00Z",
    lastMessagePreview: "Elena created the group",
    lastMessageSenderId: "u-admin",
    lastMessageKind: "system_notice",
    unreadCount: 0,
    groupDescription: "Weekly prep",
    activeMemberCount: 2,
    viewerRole: "admin",
    ...overrides,
  };
}

describe("GroupDetailsDrawer", () => {
  beforeEach(() => {
    useAuthStore.setState({
      user: ADMIN_USER,
      accessToken: "test-token",
      status: "authenticated",
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    useAuthStore.getState().reset();
  });

  it("renders group metadata, member count, role badges, and Admin-only actions", async () => {
    const group = makeGroup({ description: null, active_member_count: 2 });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(mockJsonResponse(group));

    const triggerRef = { current: null as HTMLButtonElement | null };
    const onClose = vi.fn();
    renderWithProviders(
      <>
        <button ref={triggerRef} type="button">
          Trigger
        </button>
        <GroupDetailsDrawer
          open
          conversationId="grp-1"
          restoreFocusRef={triggerRef}
          onClose={onClose}
        />
      </>,
    );

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toBeTruthy();
    expect(await screen.findByText("Study Group")).toBeTruthy();
    expect(screen.getByText("No description set.")).toBeTruthy();
    expect(screen.getByText("2 / 100 members")).toBeTruthy();
    expect(screen.getByText("Elena")).toBeTruthy();
    expect(screen.getByText("@elena")).toBeTruthy();
    expect(screen.getByText("Admin")).toBeTruthy();
    expect(screen.getByText("Marco")).toBeTruthy();
    expect(screen.getByText("@marco")).toBeTruthy();
    expect(screen.getByText("Regular Member")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Edit group" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add members" })).toBeTruthy();
  });

  it("hides Edit group and Add members buttons for a Regular Member", async () => {
    const group = makeGroup({ viewer_role: "member" });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(mockJsonResponse(group));

    renderWithProviders(
      <GroupDetailsDrawer open conversationId="grp-1" onClose={vi.fn()} />,
    );

    await screen.findByText("Study Group");
    expect(screen.queryByRole("button", { name: "Edit group" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add members" })).toBeNull();
  });

  it("disables Add members button with limit note when group has 100 active members", async () => {
    const group = makeGroup({ active_member_count: 100, max_members: 100 });
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(mockJsonResponse(group));

    renderWithProviders(
      <GroupDetailsDrawer open conversationId="grp-1" onClose={vi.fn()} />,
    );

    await screen.findByText("100 / 100 members");
    const addBtn = screen.getByRole("button", { name: "Add members" }) as HTMLButtonElement;
    expect(addBtn.disabled).toBe(true);
    expect(screen.getByText("This group has reached its 100-member limit.")).toBeTruthy();
  });

  it("updates live without reload when the group detail cache changes", async () => {
    const qc = new QueryClient({
      defaultOptions: {
        queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
        mutations: { retry: false },
      },
    });
    const initial = makeGroup({ name: "Study Group", description: "Old desc" });
    qc.setQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"], initial);

    renderWithProviders(
      <GroupDetailsDrawer open conversationId="grp-1" onClose={vi.fn()} />,
      qc,
    );

    expect(screen.getByText("Study Group")).toBeTruthy();
    expect(screen.getByText("Old desc")).toBeTruthy();

    qc.setQueryData<GroupDetailResponse>([...GROUP_DETAIL_QUERY_KEY, "grp-1"], {
      ...initial,
      name: "Algorithms Study",
      description: "Updated live desc",
      active_member_count: 3,
      members: [
        ...initial.members,
        {
          id: "u-lucia",
          display_name: "Lucia",
          username: "lucia",
          role: "member",
          joined_at: "2026-12-29T10:05:00Z",
        },
      ],
    });

    await waitFor(() => {
      expect(screen.getByText("Algorithms Study")).toBeTruthy();
      expect(screen.getByText("Updated live desc")).toBeTruthy();
      expect(screen.getByText("3 / 100 members")).toBeTruthy();
      expect(screen.getByText("Lucia")).toBeTruthy();
    });
  });

  it("switches to EditGroupForm and AddGroupMembersView inline and restores focus on close", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const group = makeGroup();
    const qc = new QueryClient({
      defaultOptions: {
        queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
        mutations: { retry: false },
      },
    });
    qc.setQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"], group);

    const triggerRef = { current: null as HTMLButtonElement | null };
    const { rerender } = renderWithProviders(
      <>
        <button ref={triggerRef} type="button">
          Open details
        </button>
        <GroupDetailsDrawer
          open
          conversationId="grp-1"
          restoreFocusRef={triggerRef}
          onClose={onClose}
        />
      </>,
      qc,
    );

    await user.click(screen.getByRole("button", { name: "Edit group" }));
    expect(screen.getByLabelText("Group name")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText("Group name")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Add members" }));
    expect(screen.getByLabelText("Search users to add")).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByLabelText("Search users to add")).toBeNull();
    expect(onClose).not.toHaveBeenCalled();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);

    rerender(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <button ref={triggerRef} type="button">
            Open details
          </button>
          <GroupDetailsDrawer
            open={false}
            conversationId="grp-1"
            restoreFocusRef={triggerRef}
            onClose={onClose}
          />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await waitFor(() => {
      expect(document.activeElement).toBe(triggerRef.current);
    });
  });

  it("renders interactive group header trigger without a separate info icon and displays member subtitle", async () => {
    const user = userEvent.setup();
    const onOpenGroupDetails = vi.fn();

    renderWithProviders(
      <ConversationPanel
        conversation={makeGroupConversation({ activeMemberCount: 3 })}
        isGroupDetailsOpen={false}
        onOpenGroupDetails={onOpenGroupDetails}
      />,
    );

    const trigger = screen.getByRole("button", {
      name: "Open group details for Study Group",
    });
    expect(trigger.getAttribute("aria-haspopup")).toBe("dialog");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(screen.getByText("3 members")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /info/i })).toBeNull();

    await user.click(trigger);
    expect(onOpenGroupDetails).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: "Leave group" })).toBeNull();
  });

  it("renders Leave group in drawer footer for both Admin and Regular Member", async () => {
    const adminGroup = makeGroup({ viewer_role: "admin" });
    const memberGroup = makeGroup({ viewer_role: "member" });
    const fetchMock = vi.spyOn(globalThis, "fetch");

    fetchMock.mockResolvedValueOnce(mockJsonResponse(adminGroup));
    const { unmount } = renderWithProviders(
      <GroupDetailsDrawer open conversationId="grp-1" onClose={vi.fn()} />,
    );
    await screen.findByText("Study Group");
    expect(screen.getByRole("button", { name: "Leave group" })).toBeTruthy();
    unmount();

    fetchMock.mockResolvedValueOnce(mockJsonResponse(memberGroup));
    renderWithProviders(
      <GroupDetailsDrawer open conversationId="grp-1" onClose={vi.fn()} />,
    );
    await screen.findByText("Study Group");
    expect(screen.getByRole("button", { name: "Leave group" })).toBeTruthy();
  });

  it("opens Leave group confirmation dialog where Cancel and Escape are no-ops", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const qc = new QueryClient({
      defaultOptions: {
        queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
        mutations: { retry: false },
      },
    });
    qc.setQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"], makeGroup({ viewer_role: "member" }));
    const fetchMock = vi.spyOn(globalThis, "fetch");

    renderWithProviders(
      <GroupDetailsDrawer open conversationId="grp-1" onClose={onClose} />,
      qc,
    );

    const leaveTrigger = screen.getByRole("button", { name: "Leave group" });
    await user.click(leaveTrigger);

    const confirmDialog = await screen.findByRole("alertdialog");
    expect(confirmDialog.textContent).toContain("Leave group?");
    expect(confirmDialog.textContent).toContain(
      "Leave Study Group? You will no longer receive new messages, and you can still read past history until you remove it from your sidebar.",
    );

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(onClose).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();

    await user.click(leaveTrigger);
    await screen.findByRole("alertdialog");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(onClose).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("confirms Leave group, updates caches preserving unread, clears draft/reply, and closes drawer", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const qc = new QueryClient({
      defaultOptions: {
        queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
        mutations: { retry: false },
      },
    });
    qc.setQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"], makeGroup({ viewer_role: "member" }));
    qc.setQueryData([...CONVERSATIONS_QUERY_KEY, "all"], {
      items: [
        {
          id: "grp-1",
          type: "group",
          title: "Study Group",
          partner: null,
          created_at: "2026-12-29T10:00:00Z",
          last_message_at: "2026-12-29T10:00:00Z",
          effective_activity_at: "2026-12-29T10:00:00Z",
          unread_count: 3,
          can_modify_messages: true,
          active_member_count: 2,
          viewer_role: "member",
          membership_status: "active",
        } satisfies ConversationSummaryResponse,
      ],
      has_more: false,
      next_cursor: null,
    });

    useDraftStore.getState().setDraft("grp-1", "unsent draft");
    useDraftStore.getState().setReplyTarget("grp-1", {
      messageId: "m-1",
      seq: 1,
      senderId: "u-admin",
      senderDisplayName: "Elena",
      bodySnippet: "hello",
    });

    const departedSummary: ConversationSummaryResponse = {
      id: "grp-1",
      type: "group",
      title: "Study Group",
      partner: null,
      created_at: "2026-12-29T10:00:00Z",
      last_message_at: "2026-12-29T10:15:00Z",
      effective_activity_at: "2026-12-29T10:15:00Z",
      last_message_preview: "Elena left",
      last_message_kind: "system_notice",
      unread_count: 3,
      can_modify_messages: false,
      group_description: null,
      active_member_count: null,
      viewer_role: null,
      membership_status: "left",
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      mockJsonResponse({
        conversation: departedSummary,
        system_notice: {
          id: "n-left",
          seq: 5,
          conversation_id: "grp-1",
          kind: "system_notice",
          system_notice_type: "member_left",
          sender_id: "u-admin",
          sender_display_name: "Elena",
          body: "Elena left",
          created_at: "2026-12-29T10:15:00Z",
        },
      }),
    );

    renderWithProviders(
      <GroupDetailsDrawer open conversationId="grp-1" onClose={onClose} />,
      qc,
    );

    await user.click(screen.getByRole("button", { name: "Leave group" }));
    const confirmButtons = screen.getAllByRole("button", { name: "Leave group" });
    await user.click(confirmButtons[confirmButtons.length - 1]!);

    await waitFor(() => {
      expect(onClose).toHaveBeenCalledTimes(1);
    });
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/conversations/grp-1/leave"),
      expect.objectContaining({ method: "POST" }),
    );
    expect(useDraftStore.getState().drafts["grp-1"]).toBeUndefined();
    expect(useDraftStore.getState().replyTargets["grp-1"]).toBeUndefined();
    expect(qc.getQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"])).toBeUndefined();
    const list = qc.getQueryData<{ items: ConversationSummaryResponse[] }>([
      ...CONVERSATIONS_QUERY_KEY,
      "all",
    ]);
    expect(list?.items[0]?.membership_status).toBe("left");
    expect(list?.items[0]?.can_modify_messages).toBe(false);
    expect(list?.items[0]?.active_member_count).toBeNull();
    expect(list?.items[0]?.viewer_role).toBeNull();
    expect(list?.items[0]?.unread_count).toBe(3);
  });

  it("surfaces honest alert error and keeps drawer open if Leave group fails", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const qc = new QueryClient({
      defaultOptions: {
        queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
        mutations: { retry: false },
      },
    });
    qc.setQueryData([...GROUP_DETAIL_QUERY_KEY, "grp-1"], makeGroup({ viewer_role: "member" }));
    useDraftStore.getState().setDraft("grp-1", "keep my draft");

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      mockJsonResponse(
        {
          error: {
            code: "group_member_not_active",
            message: "You are no longer an active member of this group.",
          },
        },
        409,
      ),
    );

    renderWithProviders(
      <GroupDetailsDrawer open conversationId="grp-1" onClose={onClose} />,
      qc,
    );

    await user.click(screen.getByRole("button", { name: "Leave group" }));
    const confirmButtons = screen.getAllByRole("button", { name: "Leave group" });
    await user.click(confirmButtons[confirmButtons.length - 1]!);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("You are no longer an active member of this group.");
    expect(onClose).not.toHaveBeenCalled();
    expect(useDraftStore.getState().drafts["grp-1"]).toBe("keep my draft");
  });
});
