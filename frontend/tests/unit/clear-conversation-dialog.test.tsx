import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRef, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { ClearConversationDialog } from "@/features/conversations/components/ClearConversationDialog";

const EXPECTED_HEADING = "Clear this chat?";
const EXPECTED_DESCRIPTION =
  "This permanently removes all previous messages from your view and clears the sidebar preview. The other person's copy of the conversation will not be affected.";

function DialogHarness({
  initialOpen = false,
  isPending = false,
  onConfirm = vi.fn(),
  onCancel = vi.fn(),
}: {
  initialOpen?: boolean;
  isPending?: boolean;
  onConfirm?: () => void;
  onCancel?: () => void;
}) {
  const [open, setOpen] = useState(initialOpen);
  const triggerRef = useRef<HTMLButtonElement>(null);

  return (
    <div>
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen(true)}
      >
        Conversation options
      </button>
      <ClearConversationDialog
        open={open}
        isPending={isPending}
        restoreFocusRef={triggerRef}
        onCancel={() => {
          onCancel();
          setOpen(false);
        }}
        onConfirm={onConfirm}
      />
    </div>
  );
}

describe("ClearConversationDialog", () => {
  it("renders nothing when closed", () => {
    render(<DialogHarness initialOpen={false} />);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("renders alertdialog in a portal with exact English copy, aria attributes, and min-h-11 buttons", () => {
    render(<DialogHarness initialOpen={true} />);

    const dialog = screen.getByRole("alertdialog");
    expect(dialog).toBeInTheDocument();
    expect(dialog.closest("body")).toBe(document.body);
    expect(dialog).toHaveAttribute("aria-modal", "true");

    const heading = screen.getByRole("heading", { name: EXPECTED_HEADING });
    const description = screen.getByText(EXPECTED_DESCRIPTION);
    expect(dialog).toHaveAttribute("aria-labelledby", heading.id);
    expect(dialog).toHaveAttribute("aria-describedby", description.id);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    const confirmButton = screen.getByRole("button", { name: "Clear chat" });
    expect(cancelButton.className).toContain("min-h-11");
    expect(confirmButton.className).toContain("min-h-11");
  });

  it("focuses Cancel initially and traps Tab / Shift+Tab between Cancel and Clear chat", async () => {
    const user = userEvent.setup();
    render(<DialogHarness initialOpen={true} />);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    const confirmButton = screen.getByRole("button", { name: "Clear chat" });

    expect(cancelButton).toHaveFocus();

    await user.tab();
    expect(confirmButton).toHaveFocus();

    await user.tab();
    expect(cancelButton).toHaveFocus();

    await user.tab({ shift: true });
    expect(confirmButton).toHaveFocus();

    await user.tab({ shift: true });
    expect(cancelButton).toHaveFocus();
  });

  it("cancels and restores focus when clicking Cancel", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const onConfirm = vi.fn();
    render(<DialogHarness onCancel={onCancel} onConfirm={onConfirm} />);

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    await user.click(trigger);
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("closes on Escape with preventDefault/stopPropagation and restores focus", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const onConfirm = vi.fn();
    const windowKeyListener = vi.fn();
    window.addEventListener("keydown", windowKeyListener);

    try {
      render(<DialogHarness onCancel={onCancel} onConfirm={onConfirm} />);
      const trigger = screen.getByRole("button", { name: "Conversation options" });
      await user.click(trigger);

      const dialog = screen.getByRole("alertdialog");
      const escapeEvent = new KeyboardEvent("keydown", {
        key: "Escape",
        bubbles: true,
        cancelable: true,
      });
      dialog.dispatchEvent(escapeEvent);

      expect(escapeEvent.defaultPrevented).toBe(true);
      expect(onCancel).toHaveBeenCalledTimes(1);
      expect(onConfirm).not.toHaveBeenCalled();
      expect(windowKeyListener).not.toHaveBeenCalled();
      expect(trigger).toHaveFocus();
    } finally {
      window.removeEventListener("keydown", windowKeyListener);
    }
  });

  it("closes on backdrop click when not pending and ignores backdrop click when pending", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn();
    const { rerender } = render(<DialogHarness initialOpen={false} onCancel={onCancel} />);

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    await user.click(trigger);

    const backdrop = screen.getByTestId("clear-dialog-backdrop");
    fireEvent.click(backdrop);
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();

    rerender(<DialogHarness initialOpen={true} isPending={true} onCancel={onCancel} />);
    const pendingBackdrop = screen.getByTestId("clear-dialog-backdrop");
    fireEvent.click(pendingBackdrop);
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("shows disabled Clearing... state when pending and invokes onConfirm when clicked", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const { rerender } = render(
      <DialogHarness initialOpen={true} isPending={false} onConfirm={onConfirm} onCancel={onCancel} />,
    );

    const confirmButton = screen.getByRole("button", { name: "Clear chat" });
    await user.click(confirmButton);
    expect(onConfirm).toHaveBeenCalledTimes(1);

    rerender(
      <DialogHarness initialOpen={true} isPending={true} onConfirm={onConfirm} onCancel={onCancel} />,
    );
    const pendingCancel = screen.getByRole("button", { name: "Cancel" });
    const pendingConfirm = screen.getByRole("button", { name: "Clearing..." });
    expect(pendingCancel).toBeDisabled();
    expect(pendingConfirm).toBeDisabled();

    // Escape does not dismiss while pending.
    fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Escape" });
    expect(onCancel).not.toHaveBeenCalled();
  });
});
