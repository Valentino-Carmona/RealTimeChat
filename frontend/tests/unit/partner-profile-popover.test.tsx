import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PartnerProfilePopover } from "@/features/blocking/components/PartnerProfilePopover";

function Harness({
  isBlockedByMe = false,
  isPending = false,
  onClose = () => {},
}: {
  isBlockedByMe?: boolean;
  isPending?: boolean;
  onClose?: () => void;
}) {
  const [open, setOpen] = useState(true);
  const triggerRef = useRef<HTMLButtonElement>(null);

  return (
    <div>
      <button ref={triggerRef} type="button" onClick={() => setOpen(true)}>
        Trigger
      </button>
      <button type="button">Outside</button>
      <PartnerProfilePopover
        open={open}
        displayName="Bob"
        username="bob_dev"
        isBlockedByMe={isBlockedByMe}
        isPending={isPending}
        restoreFocusRef={triggerRef}
        onBlockClick={() => {}}
        onUnblockClick={() => {}}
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

  it("closes on outside mousedown and restores focus to trigger", () => {
    const onClose = vi.fn();
    render(<Harness onClose={onClose} />);

    const trigger = screen.getByRole("button", { name: "Trigger" });
    expect(screen.getByRole("dialog", { name: "Bob profile" })).toBeTruthy();

    fireEvent.mouseDown(screen.getByRole("button", { name: "Outside" }));

    expect(onClose).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog", { name: "Bob profile" })).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("blocks outside mousedown and Escape dismissal while isPending is true", () => {
    const onClose = vi.fn();
    render(<Harness isBlockedByMe isPending onClose={onClose} />);

    const dialog = screen.getByRole("dialog", { name: "Bob profile" });
    fireEvent.mouseDown(screen.getByRole("button", { name: "Outside" }));
    fireEvent.keyDown(dialog, { key: "Escape" });

    expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog", { name: "Bob profile" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Unblocking..." })).toBeTruthy();
  });

  it("restores focus when unmounted while open", () => {
    function UnmountHarness() {
      const [mounted, setMounted] = useState(true);
      const triggerRef = useRef<HTMLButtonElement>(null);

      return (
        <div>
          <button ref={triggerRef} type="button">
            Trigger
          </button>
          <button type="button" onClick={() => setMounted(false)}>
            Unmount
          </button>
          {mounted && (
            <PartnerProfilePopover
              open
              displayName="Bob"
              username="bob_dev"
              isBlockedByMe={false}
              restoreFocusRef={triggerRef}
              onBlockClick={() => {}}
              onUnblockClick={() => {}}
              onClose={() => {}}
            />
          )}
        </div>
      );
    }

    render(<UnmountHarness />);
    const trigger = screen.getByRole("button", { name: "Trigger" });
    expect(screen.getByRole("dialog", { name: "Bob profile" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Unmount" }));

    expect(screen.queryByRole("dialog", { name: "Bob profile" })).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });
});
