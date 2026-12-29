import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  GroupConfirmDialog,
  type GroupConfirmDialogVariant,
} from "@/features/conversations/components/GroupConfirmDialog";

function Harness({
  variant,
  groupName = "Engineering",
  targetDisplayName = "Marco",
  isPending = false,
  onConfirm = vi.fn(),
  onCancel = vi.fn(),
}: {
  variant: GroupConfirmDialogVariant;
  groupName?: string;
  targetDisplayName?: string;
  isPending?: boolean;
  onConfirm?: () => void;
  onCancel?: () => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>
        Trigger
      </button>
      <GroupConfirmDialog
        open={open}
        variant={variant}
        groupName={groupName}
        targetDisplayName={targetDisplayName}
        isPending={isPending}
        onCancel={() => {
          onCancel();
          setOpen(false);
        }}
        onConfirm={onConfirm}
      />
    </div>
  );
}

describe("GroupConfirmDialog", () => {
  it("renders exact copy for remove_member variant", () => {
    render(
      <GroupConfirmDialog
        open
        variant="remove_member"
        groupName="Engineering"
        targetDisplayName="Marco"
        onCancel={vi.fn()}
        onConfirm={vi.fn()}
      />,
    );

    expect(screen.getByRole("alertdialog")).toBeTruthy();
    expect(screen.getByText("Remove member?")).toBeTruthy();
    expect(
      screen.getByText(
        "Remove Marco from Engineering? They will no longer receive new messages from this group.",
      ),
    ).toBeTruthy();
    const cancelBtn = screen.getByRole("button", { name: "Cancel" });
    const confirmBtn = screen.getByRole("button", { name: "Remove" });
    expect(cancelBtn.className).toContain("min-h-11");
    expect(confirmBtn.className).toContain("min-h-11");
  });

  it("renders exact copy for leave_group variant", () => {
    render(
      <GroupConfirmDialog
        open
        variant="leave_group"
        groupName="Engineering"
        onCancel={vi.fn()}
        onConfirm={vi.fn()}
      />,
    );

    expect(screen.getByText("Leave group?")).toBeTruthy();
    expect(
      screen.getByText(
        "Leave Engineering? You will no longer receive new messages, and you can still read past history until you remove it from your sidebar.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Leave group" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeTruthy();
  });

  it("renders exact copy for remove_from_sidebar variant", () => {
    render(
      <GroupConfirmDialog
        open
        variant="remove_from_sidebar"
        groupName="Engineering"
        onCancel={vi.fn()}
        onConfirm={vi.fn()}
      />,
    );

    expect(screen.getByText("Remove group from sidebar?")).toBeTruthy();
    expect(
      screen.getByText(
        "Remove Engineering from your sidebar? Your past history for this group will be permanently discarded if you are added back later.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove from sidebar" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeTruthy();
  });

  it("traps focus, handles Escape/backdrop/Cancel as no-op, and restores focus", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(<Harness variant="remove_member" onConfirm={onConfirm} onCancel={onCancel} />);

    const trigger = screen.getByRole("button", { name: "Trigger" });
    await user.click(trigger);

    const cancelBtn = screen.getByRole("button", { name: "Cancel" });
    const confirmBtn = screen.getByRole("button", { name: "Remove" });
    expect(document.activeElement).toBe(cancelBtn);

    await user.tab();
    expect(document.activeElement).toBe(confirmBtn);

    await user.tab();
    expect(document.activeElement).toBe(cancelBtn);

    await user.keyboard("{Escape}");
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(trigger);

    await user.click(trigger);
    await user.click(screen.getByTestId("group-confirm-dialog-backdrop"));
    expect(onCancel).toHaveBeenCalledTimes(2);
    expect(onConfirm).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(trigger);
  });

  it("disables controls and ignores Escape/backdrop when isPending", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const onConfirm = vi.fn();
    render(
      <GroupConfirmDialog
        open
        variant="leave_group"
        groupName="Engineering"
        isPending
        onCancel={onCancel}
        onConfirm={onConfirm}
      />,
    );

    const cancelBtn = screen.getByRole("button", { name: "Cancel" }) as HTMLButtonElement;
    const confirmBtn = screen.getByRole("button", { name: "Leaving..." }) as HTMLButtonElement;
    expect(cancelBtn.disabled).toBe(true);
    expect(confirmBtn.disabled).toBe(true);

    await user.keyboard("{Escape}");
    await user.click(screen.getByTestId("group-confirm-dialog-backdrop"));
    expect(onCancel).not.toHaveBeenCalled();
    expect(onConfirm).not.toHaveBeenCalled();
  });
});
