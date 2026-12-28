import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BlockUserDialog } from "@/features/blocking/components/BlockUserDialog";

function DialogHarness({
  initialOpen = false,
  displayName = "Sam  Lee",
  isPending = false,
  onCancel = vi.fn(),
  onConfirm = vi.fn(),
}: {
  initialOpen?: boolean;
  displayName?: string;
  isPending?: boolean;
  onCancel?: () => void;
  onConfirm?: () => void;
}) {
  const [open, setOpen] = useState(initialOpen);
  const triggerRef = useRef<HTMLButtonElement>(null);

  return (
    <div>
      <button ref={triggerRef} type="button" onClick={() => setOpen(true)}>
        Block trigger
      </button>
      <BlockUserDialog
        open={open}
        displayName={displayName}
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

describe("BlockUserDialog", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders nothing when closed", () => {
    render(<DialogHarness initialOpen={false} />);
    expect(screen.queryByRole("alertdialog")).toBeNull();
  });

  it("renders portal alertdialog with discretion English copy and min-h-11 controls", () => {
    render(<DialogHarness initialOpen={true} displayName="Sam  Lee" />);

    const dialog = screen.getByRole("alertdialog");
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(dialog.getAttribute("aria-labelledby")).toBeTruthy();
    expect(dialog.getAttribute("aria-describedby")).toBeTruthy();
    expect(document.body.contains(dialog)).toBe(true);

    expect(
      screen.getByText((_, el) => el?.tagName === "H2" && el.textContent === "Block Sam  Lee?"),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "You will no longer receive direct messages from this person. They will not be notified.",
      ),
    ).toBeTruthy();

    const cancelBtn = screen.getByRole("button", { name: "Cancel" });
    const confirmBtn = screen.getByRole("button", { name: "Block" });
    expect(cancelBtn.className).toContain("min-h-11");
    expect(confirmBtn.className).toContain("min-h-11");
  });

  it("traps Tab and Shift+Tab focus between Cancel and Block buttons", () => {
    render(<DialogHarness initialOpen={true} />);

    const cancelBtn = screen.getByRole("button", { name: "Cancel" });
    const confirmBtn = screen.getByRole("button", { name: "Block" });
    expect(document.activeElement).toBe(cancelBtn);

    fireEvent.keyDown(cancelBtn, { key: "Tab" });
    expect(document.activeElement).toBe(confirmBtn);

    fireEvent.keyDown(confirmBtn, { key: "Tab" });
    expect(document.activeElement).toBe(cancelBtn);

    fireEvent.keyDown(cancelBtn, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(confirmBtn);
  });

  it("dismisses on Cancel, backdrop click, and Escape as no-op restoring focus", () => {
    const onCancel = vi.fn();
    const onConfirm = vi.fn();
    const windowKeyListener = vi.fn();
    window.addEventListener("keydown", windowKeyListener);

    try {
      render(<DialogHarness onCancel={onCancel} onConfirm={onConfirm} />);
      const trigger = screen.getByRole("button", { name: "Block trigger" });

      // Cancel button
      fireEvent.click(trigger);
      fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
      expect(onCancel).toHaveBeenCalledTimes(1);
      expect(onConfirm).not.toHaveBeenCalled();
      expect(screen.queryByRole("alertdialog")).toBeNull();
      expect(document.activeElement).toBe(trigger);

      // Backdrop click
      fireEvent.click(trigger);
      fireEvent.click(screen.getByTestId("block-dialog-backdrop"));
      expect(onCancel).toHaveBeenCalledTimes(2);
      expect(onConfirm).not.toHaveBeenCalled();
      expect(screen.queryByRole("alertdialog")).toBeNull();
      expect(document.activeElement).toBe(trigger);

      // Escape key with stopPropagation
      fireEvent.click(trigger);
      const dialog = screen.getByRole("alertdialog");
      const esc = new KeyboardEvent("keydown", {
        key: "Escape",
        bubbles: true,
        cancelable: true,
      });
      act(() => {
        dialog.dispatchEvent(esc);
      });
      expect(esc.defaultPrevented).toBe(true);
      expect(windowKeyListener).not.toHaveBeenCalled();
      expect(onCancel).toHaveBeenCalledTimes(3);
      expect(onConfirm).not.toHaveBeenCalled();
      expect(document.activeElement).toBe(trigger);
    } finally {
      window.removeEventListener("keydown", windowKeyListener);
    }
  });

  it("disables controls and ignores dismissal while pending", () => {
    const onCancel = vi.fn();
    render(<DialogHarness initialOpen={true} isPending={true} onCancel={onCancel} />);

    const cancelBtn = screen.getByRole("button", { name: "Cancel" }) as HTMLButtonElement;
    const pendingBtn = screen.getByRole("button", { name: "Blocking..." }) as HTMLButtonElement;
    expect(cancelBtn.disabled).toBe(true);
    expect(pendingBtn.disabled).toBe(true);

    fireEvent.click(screen.getByTestId("block-dialog-backdrop"));
    fireEvent.keyDown(screen.getByRole("alertdialog"), { key: "Escape" });
    expect(onCancel).not.toHaveBeenCalled();
  });
});
