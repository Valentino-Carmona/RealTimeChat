import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { JumpToLatestButton } from "@/features/messaging/components/JumpToLatestButton";
import { UnreadDivider } from "@/features/messaging/components/UnreadDivider";

afterEach(cleanup);

describe("UnreadDivider", () => {
  it("renders a separator with exact 'Unread messages' text and semantic contrast tokens", () => {
    render(<UnreadDivider />);

    const separator = screen.getByRole("separator", { name: "Unread messages" });
    expect(separator).toBeInTheDocument();
    expect(separator).toHaveTextContent("Unread messages");

    const label = screen.getByText("Unread messages");
    expect(label.className).toContain("bg-unread-divider-surface");
    expect(label.className).toContain("text-unread-divider-foreground");
  });
});

describe("JumpToLatestButton", () => {
  it("renders exact 'Jump to latest' label with 44x44px minimum touch target and no badge at 0", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();

    render(<JumpToLatestButton pendingNewCount={0} onClick={onClick} />);

    const button = screen.getByRole("button", { name: "Jump to latest" });
    expect(button).toBeInTheDocument();
    expect(button.className).toContain("min-h-11");
    expect(button.className).toContain("min-w-11");
    expect(button.className).toContain("bg-jump-latest-surface");
    expect(button.className).toContain("text-jump-latest-foreground");
    expect(button).not.toHaveTextContent("99+");

    await user.click(button);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("renders exact waiting count badge for 1 and 99 with singular/plural aria-label", () => {
    const { rerender } = render(<JumpToLatestButton pendingNewCount={1} onClick={vi.fn()} />);

    const singularButton = screen.getByRole("button", { name: "Jump to latest, 1 new message" });
    expect(singularButton).toBeInTheDocument();
    expect(singularButton).toHaveTextContent("Jump to latest");
    expect(singularButton).toHaveTextContent("1");

    rerender(<JumpToLatestButton pendingNewCount={99} onClick={vi.fn()} />);

    const pluralButton = screen.getByRole("button", { name: "Jump to latest, 99 new messages" });
    expect(pluralButton).toBeInTheDocument();
    expect(pluralButton).toHaveTextContent("99");
  });

  it("caps the visible waiting count badge at '99+' while preserving exact count in aria-label", () => {
    render(<JumpToLatestButton pendingNewCount={125} onClick={vi.fn()} />);

    const button = screen.getByRole("button", { name: "Jump to latest, 125 new messages" });
    expect(button).toBeInTheDocument();
    expect(button).toHaveTextContent("Jump to latest");
    expect(button).toHaveTextContent("99+");
    expect(button).not.toHaveTextContent("125");
  });
});
