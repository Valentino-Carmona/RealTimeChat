import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GROUP_DETAIL_QUERY_KEY } from "@/features/conversations/api";
import { AddGroupMembersView } from "@/features/conversations/components/AddGroupMembersView";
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
