import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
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
      <button ref={triggerRef} type="button" onClick={() => setOpen(true)}>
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
  afterEach(() => {
    cleanup();
  });

  it("renders nothing when closed", () => {
    render(<DialogHarness initialOpen={false} />);
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("renders alertdialog in a portal with exact English copy, aria attributes, and min-h-11 buttons", () => {
    render(<DialogHarness initialOpen={true} />);

    const dialog = screen.getByRole("alertdialog");
    expect(dialog.closest("body")).toBe(document.body);
    expect(dialog.getAttribute("aria-modal")).toBe("true");

    const heading = screen.getByRole("heading", { name: EXPECTED_HEADING });
    const description = screen.getByText(EXPECTED_DESCRIPTION);
    expect(dialog.getAttribute("aria-labelledby")).toBe(heading.id);
    expect(dialog.getAttribute("aria-describedby")).toBe(description.id);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    const confirmButton = screen.getByRole("button", { name: "Clear chat" });
    expect(cancelButton.className).toContain("min-h-11");
    expect(confirmButton.className).toContain("min-h-11");
  });

  it("focuses Cancel initially and traps Tab / Shift+Tab between Cancel and Clear chat", () => {
    render(<DialogHarness initialOpen={true} />);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    const confirmButton = screen.getByRole("button", { name: "Clear chat" });

    expect(document.activeElement).toBe(cancelButton);

    fireEvent.keyDown(cancelButton, { key: "Tab" });
    expect(document.activeElement).toBe(confirmButton);

    fireEvent.keyDown(confirmButton, { key: "Tab" });
    expect(document.activeElement).toBe(cancelButton);

    fireEvent.keyDown(cancelButton, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(confirmButton);

    fireEvent.keyDown(confirmButton, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(cancelButton);
  });

  it("cancels and restores focus when clicking Cancel", () => {
    const onCancel = vi.fn();
    const onConfirm = vi.fn();
    render(<DialogHarness onCancel={onCancel} onConfirm={onConfirm} />);

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    fireEvent.click(trigger);
    expect(screen.getByRole("alertdialog")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("closes on Escape with preventDefault/stopPropagation and restores focus", () => {
    const onCancel = vi.fn();
    const onConfirm = vi.fn();
    const windowKeyListener = vi.fn();
    window.addEventListener("keydown", windowKeyListener);

    try {
      render(<DialogHarness onCancel={onCancel} onConfirm={onConfirm} />);
      const trigger = screen.getByRole("button", { name: "Conversation options" });
      fireEvent.click(trigger);

      const dialog = screen.getByRole("alertdialog");
      const escapeEvent = new KeyboardEvent("keydown", {
        key: "Escape",
        bubbles: true,
        cancelable: true,
      });
      act(() => {
        dialog.dispatchEvent(escapeEvent);
      });

      expect(escapeEvent.defaultPrevented).toBe(true);
      expect(onCancel).toHaveBeenCalledTimes(1);
      expect(onConfirm).not.toHaveBeenCalled();
      expect(windowKeyListener).not.toHaveBeenCalled();
      expect(document.activeElement).toBe(trigger);
    } finally {
      window.removeEventListener("keydown", windowKeyListener);
    }
  });

  it("closes on backdrop click when not pending and ignores backdrop click when pending", () => {
    const onCancel = vi.fn();
    const { rerender } = render(<DialogHarness initialOpen={false} onCancel={onCancel} />);

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    fireEvent.click(trigger);

    const backdrop = screen.getByTestId("clear-dialog-backdrop");
    fireEvent.click(backdrop);
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alertdialog")).toBeNull();

    rerender(
      <DialogHarness key="pending" initialOpen={true} isPending={true} onCancel={onCancel} />,
    );
    const pendingBackdrop = screen.getByTestId("clear-dialog-backdrop");
    fireEvent.click(pendingBackdrop);
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("shows disabled Clearing... state when pending and invokes onConfirm when clicked", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const { rerender } = render(
      <DialogHarness
        initialOpen={true}
        isPending={false}
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    );

    const confirmButton = screen.getByRole("button", { name: "Clear chat" });
    fireEvent.click(confirmButton);
    expect(onConfirm).toHaveBeenCalledTimes(1);

    rerender(
      <DialogHarness
        initialOpen={true}
        isPending={true}
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    );
    const pendingCancel = screen.getByRole("button", { name: "Cancel" }) as HTMLButtonElement;
    const pendingConfirm = screen.getByRole("button", { name: "Clearing..." }) as HTMLButtonElement;
    expect(pendingCancel.disabled).toBe(true);
    expect(pendingConfirm.disabled).toBe(true);

    // Escape does not dismiss while pending.
    fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Escape" });
    expect(onCancel).not.toHaveBeenCalled();
  });
});
