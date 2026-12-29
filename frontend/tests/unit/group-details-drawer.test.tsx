import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CONVERSATIONS_QUERY_KEY, GROUP_DETAIL_QUERY_KEY } from "@/features/conversations/api";
import { AddGroupMembersView } from "@/features/conversations/components/AddGroupMembersView";
import { EditGroupForm } from "@/features/conversations/components/EditGroupForm";
import type { GroupDetailResponse } from "@/features/conversations/types";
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
    await user.clear(nameInput);
    await user.type(nameInput, "A".repeat(101));
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByText("Group name must be between 1 and 100 characters.")).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();

    // Valid name, description > 500 chars
    await user.clear(nameInput);
    await user.type(nameInput, "Valid Group");
    await user.clear(descInput);
    await user.type(descInput, "D".repeat(501));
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
