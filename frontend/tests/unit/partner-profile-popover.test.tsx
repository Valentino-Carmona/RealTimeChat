import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PartnerProfilePopover } from "@/features/blocking/components/PartnerProfilePopover";

function PopoverHarness({
  initialOpen = false,
  displayName = "Sam  Lee",
  username = "Sam_Dev",
  isBlockedByMe = false,
  isPending = false,
  onBlockClick = vi.fn(),
  onUnblockClick = vi.fn(),
  onClose = vi.fn(),
}: {
  initialOpen?: boolean;
  displayName?: string;
  username?: string;
  isBlockedByMe?: boolean;
  isPending?: boolean;
  onBlockClick?: () => void;
  onUnblockClick?: () => void;
  onClose?: () => void;
}) {
  const [open, setOpen] = useState(initialOpen);
  const triggerRef = useRef<HTMLButtonElement>(null);

  return (
    <div>
      <button ref={triggerRef} type="button" onClick={() => setOpen(true)}>
        View profile
      </button>
      <div data-testid="outside-area">Outside</div>
      <PartnerProfilePopover
        open={open}
        displayName={displayName}
        username={username}
        isBlockedByMe={isBlockedByMe}
        isPending={isPending}
        restoreFocusRef={triggerRef}
        onBlockClick={onBlockClick}
        onUnblockClick={onUnblockClick}
        onClose={() => {
          onClose();
          setOpen(false);
        }}
      />
    </div>
  );
}

describe("PartnerProfilePopover", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders nothing when closed", () => {
    render(<PopoverHarness initialOpen={false} />);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("renders dialog with live display_name preserving spaces, immutable @username, min-h-11 controls, and zero prohibited controls", () => {
    render(<PopoverHarness initialOpen={true} displayName="Sam  Lee" username="Sam_Dev" />);

    const dialog = screen.getByRole("dialog");
    expect(dialog.getAttribute("aria-label")).toBe("Sam  Lee profile");

    const nameEl = screen.getByText(
      (_, el) => el?.tagName === "H2" && el.textContent === "Sam  Lee",
    );
    expect(nameEl.className).toContain("whitespace-pre");
    expect(screen.getByText("@Sam_Dev")).toBeTruthy();

    const closeBtn = screen.getByRole("button", { name: "Close" });
    const blockBtn = screen.getByRole("button", { name: "Block" });
    expect(closeBtn.className).toContain("min-h-11");
    expect(closeBtn.className).toContain("min-w-11");
    expect(blockBtn.className).toContain("min-h-11");

    // Zero prohibited controls (report, flag, avatar upload, bio, phone, media).
    expect(screen.queryByRole("button", { name: /report|flag|upload|call|video/i })).toBeNull();
    expect(screen.queryByText(/bio|phone number|gallery/i)).toBeNull();
  });

  it("switches primary action between Block and Unblock and handles pending Unblocking state", () => {
    const onBlockClick = vi.fn();
    const onUnblockClick = vi.fn();

    const { rerender } = render(
      <PopoverHarness
        initialOpen={true}
        isBlockedByMe={false}
        onBlockClick={onBlockClick}
        onUnblockClick={onUnblockClick}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Block" }));
    expect(onBlockClick).toHaveBeenCalledTimes(1);
    expect(onUnblockClick).not.toHaveBeenCalled();

    rerender(
      <PopoverHarness
        initialOpen={true}
        isBlockedByMe={true}
        isPending={false}
        onBlockClick={onBlockClick}
        onUnblockClick={onUnblockClick}
      />,
    );
    const unblockBtn = screen.getByRole("button", { name: "Unblock" });
    expect(unblockBtn.className).toContain("min-h-11");
    fireEvent.click(unblockBtn);
    expect(onUnblockClick).toHaveBeenCalledTimes(1);

    rerender(
      <PopoverHarness
        initialOpen={true}
        isBlockedByMe={true}
        isPending={true}
        onBlockClick={onBlockClick}
        onUnblockClick={onUnblockClick}
      />,
    );
    const pendingBtn = screen.getByRole("button", { name: "Unblocking..." }) as HTMLButtonElement;
    expect(pendingBtn.disabled).toBe(true);
  });

  it("closes on Close button click and restores focus to trigger", () => {
    const onClose = vi.fn();
    render(<PopoverHarness onClose={onClose} />);

    const trigger = screen.getByRole("button", { name: "View profile" });
    fireEvent.click(trigger);
    expect(screen.getByRole("dialog")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("closes on Escape with preventDefault/stopPropagation and restores focus", () => {
    const onClose = vi.fn();
    const windowKeyListener = vi.fn();
    window.addEventListener("keydown", windowKeyListener);

    try {
      render(<PopoverHarness onClose={onClose} />);
      const trigger = screen.getByRole("button", { name: "View profile" });
      fireEvent.click(trigger);

      const dialog = screen.getByRole("dialog");
      const escapeEvent = new KeyboardEvent("keydown", {
        key: "Escape",
        bubbles: true,
        cancelable: true,
      });
      act(() => {
        dialog.dispatchEvent(escapeEvent);
      });

      expect(escapeEvent.defaultPrevented).toBe(true);
      expect(onClose).toHaveBeenCalledTimes(1);
      expect(windowKeyListener).not.toHaveBeenCalled();
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(document.activeElement).toBe(trigger);
    } finally {
      window.removeEventListener("keydown", windowKeyListener);
    }
  });

  it("closes on outside click and restores focus", () => {
    const onClose = vi.fn();
    render(<PopoverHarness onClose={onClose} />);

    const trigger = screen.getByRole("button", { name: "View profile" });
    fireEvent.click(trigger);
    expect(screen.getByRole("dialog")).toBeTruthy();

    fireEvent.mouseDown(screen.getByTestId("outside-area"));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });
});
