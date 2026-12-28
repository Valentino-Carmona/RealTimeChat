import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BlockedComposerNotice } from "@/features/blocking/components/BlockedComposerNotice";

describe("BlockedComposerNotice", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders accessible blocked notice with Unblock button and zero textarea or Send button", () => {
    const onUnblock = vi.fn();
    render(
      <BlockedComposerNotice displayName="Sam  Lee" isPending={false} onUnblock={onUnblock} />,
    );

    const region = screen.getByRole("region", { name: "Blocked contact notice" });
    expect(region).toBeTruthy();
    expect(region.textContent).toContain("You blocked Sam  Lee. Unblock to send messages.");

    const unblockBtn = screen.getByRole("button", { name: "Unblock" });
    expect(unblockBtn.className).toContain("min-h-11");

    // Complete replacement: zero text input or Send button.
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button", { name: /send/i })).toBeNull();

    fireEvent.click(unblockBtn);
    expect(onUnblock).toHaveBeenCalledTimes(1);
  });

  it("shows disabled Unblocking... state while pending", () => {
    render(
      <BlockedComposerNotice displayName="Sam" isPending={true} onUnblock={vi.fn()} />,
    );

    const pendingBtn = screen.getByRole("button", { name: "Unblocking..." }) as HTMLButtonElement;
    expect(pendingBtn.disabled).toBe(true);
  });
});
