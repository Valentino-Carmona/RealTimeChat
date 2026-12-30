import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DepartedGroupComposerNotice } from "@/features/conversations/components/DepartedGroupComposerNotice";

describe("DepartedGroupComposerNotice", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders read-only notice copy and a >=44px Remove from sidebar button", () => {
    const onRemove = vi.fn();
    render(<DepartedGroupComposerNotice onRemoveFromSidebar={onRemove} />);

    const region = screen.getByRole("region", { name: "Departed group notice" });
    expect(region).toBeTruthy();
    expect(screen.getByText("You are no longer a member of this group.")).toBeTruthy();

    const button = screen.getByRole("button", { name: "Remove from sidebar" }) as HTMLButtonElement;
    expect(button.disabled).toBe(false);
    expect(button.className).toContain("min-h-11");

    fireEvent.click(button);
    expect(onRemove).toHaveBeenCalledTimes(1);
  });

  it("disables the button and shows pending label when removal is pending", () => {
    const onRemove = vi.fn();
    render(<DepartedGroupComposerNotice isPending onRemoveFromSidebar={onRemove} />);

    const button = screen.getByRole("button", { name: "Removing..." }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onRemove).not.toHaveBeenCalled();
  });
});
