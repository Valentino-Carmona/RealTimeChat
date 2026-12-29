import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { GroupMemberActionMenu } from "@/features/conversations/components/GroupMemberActionMenu";
import type { GroupMemberResponse } from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";

const removeMutateAsync = vi.fn();

vi.mock("@/features/conversations/api", async () => {
  const actual = await vi.importActual<typeof import("@/features/conversations/api")>(
    "@/features/conversations/api",
  );
  return {
    ...actual,
    useRemoveGroupMember: () => ({
      mutateAsync: removeMutateAsync,
      isPending: false,
    }),
  };
});

const REGULAR_MEMBER: GroupMemberResponse = {
  id: "user-carol",
  display_name: "Carol",
  username: "carol",
  role: "member",
  joined_at: "2026-12-29T12:00:00Z",
};

const OTHER_ADMIN: GroupMemberResponse = {
  id: "user-bob",
  display_name: "Bob",
  username: "bob",
  role: "admin",
  joined_at: "2026-12-29T12:00:00Z",
};

const CURRENT_ADMIN: GroupMemberResponse = {
  id: "user-alice",
  display_name: "Alice",
  username: "alice",
  role: "admin",
  joined_at: "2026-12-29T12:00:00Z",
};

function renderWithClient(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
}

describe("GroupMemberActionMenu (remove flow)", () => {
  it("renders nothing for a Regular Member viewer", () => {
    const { container } = renderWithClient(
      <GroupMemberActionMenu
        conversationId="conv-1"
        groupName="Engineering"
        member={REGULAR_MEMBER}
        viewerRole="member"
        currentUserId="user-bob"
      />,
    );

    expect(container.innerHTML).toBe("");
  });

  it("renders nothing on the Admin's own row when only remove action exists", () => {
    const { container } = renderWithClient(
      <GroupMemberActionMenu
        conversationId="conv-1"
        groupName="Engineering"
        member={CURRENT_ADMIN}
        viewerRole="admin"
        currentUserId="user-alice"
      />,
    );

    expect(container.innerHTML).toBe("");
  });

  it("exposes Remove from group for another Regular Member and another Admin", async () => {
    const user = userEvent.setup();
    renderWithClient(
      <>
        <GroupMemberActionMenu
          conversationId="conv-1"
          groupName="Engineering"
          member={REGULAR_MEMBER}
          viewerRole="admin"
          currentUserId="user-alice"
        />
        <GroupMemberActionMenu
          conversationId="conv-1"
          groupName="Engineering"
          member={OTHER_ADMIN}
          viewerRole="admin"
          currentUserId="user-alice"
        />
      </>,
    );

    const carolTrigger = screen.getByRole("button", { name: "Member actions for Carol" });
    expect(carolTrigger.getAttribute("aria-haspopup")).toBe("menu");
    expect(carolTrigger.className).toContain("min-h-11");
    expect(carolTrigger.className).toContain("min-w-11");

    await user.click(carolTrigger);
    expect(screen.getByRole("menuitem", { name: "Remove from group" })).toBeTruthy();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();

    const bobTrigger = screen.getByRole("button", { name: "Member actions for Bob" });
    await user.click(bobTrigger);
    expect(screen.getByRole("menuitem", { name: "Remove from group" })).toBeTruthy();
  });

  it("opens Remove confirmation dialog and treats Cancel as a no-op", async () => {
    removeMutateAsync.mockReset();
    const user = userEvent.setup();
    renderWithClient(
      <GroupMemberActionMenu
        conversationId="conv-1"
        groupName="Engineering"
        member={REGULAR_MEMBER}
        viewerRole="admin"
        currentUserId="user-alice"
      />,
    );

    await user.click(screen.getByRole("button", { name: "Member actions for Carol" }));
    await user.click(screen.getByRole("menuitem", { name: "Remove from group" }));

    expect(screen.getByRole("alertdialog")).toBeTruthy();
    expect(
      screen.getByText(
        "Remove Carol from Engineering? They will no longer receive new messages from this group.",
      ),
    ).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(removeMutateAsync).not.toHaveBeenCalled();
  });

  it("confirms removal and calls useRemoveGroupMember with target member id", async () => {
    removeMutateAsync.mockReset();
    removeMutateAsync.mockResolvedValueOnce({
      removed_user_id: REGULAR_MEMBER.id,
    });
    const user = userEvent.setup();
    renderWithClient(
      <GroupMemberActionMenu
        conversationId="conv-1"
        groupName="Engineering"
        member={REGULAR_MEMBER}
        viewerRole="admin"
        currentUserId="user-alice"
      />,
    );

    await user.click(screen.getByRole("button", { name: "Member actions for Carol" }));
    await user.click(screen.getByRole("menuitem", { name: "Remove from group" }));
    await user.click(screen.getByRole("button", { name: "Remove" }));

    await waitFor(() => {
      expect(removeMutateAsync).toHaveBeenCalledWith(REGULAR_MEMBER.id);
    });
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("surfaces an honest error alert when removal fails", async () => {
    removeMutateAsync.mockReset();
    removeMutateAsync.mockRejectedValueOnce(
      new ApiError({
        status: 409,
        code: "group_member_not_active",
        message: "That user is no longer an active member of this group.",
      }),
    );
    const onError = vi.fn();
    const user = userEvent.setup();
    renderWithClient(
      <GroupMemberActionMenu
        conversationId="conv-1"
        groupName="Engineering"
        member={REGULAR_MEMBER}
        viewerRole="admin"
        currentUserId="user-alice"
        onError={onError}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Member actions for Carol" }));
    await user.click(screen.getByRole("menuitem", { name: "Remove from group" }));
    await user.click(screen.getByRole("button", { name: "Remove" }));

    await waitFor(() => {
      expect(onError).toHaveBeenCalledWith(
        "That user is no longer an active member of this group.",
      );
    });
  });
});
