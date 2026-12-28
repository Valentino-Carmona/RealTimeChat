import { act, fireEvent, render, screen } from "@testing-library/react";
import { createRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ConversationSearchBar } from "@/features/messaging/components/ConversationSearchBar";
import { linkifyPlainText } from "@/features/messaging/linkify";

describe("linkifyPlainText with highlightQuery (US-34)", () => {
  it("highlights literal case-insensitive matches while preserving links and formatting", () => {
    const text = "Check *deadline* at https://example.com/deadline-doc and next DEADLINE.";
    render(<p data-testid="msg">{linkifyPlainText(text, "deadline")}</p>);

    const container = screen.getByTestId("msg");
    const marks = container.querySelectorAll('mark[data-search-match="true"]');
    expect(marks).toHaveLength(3);
    expect(Array.from(marks).map((m) => m.textContent)).toEqual([
      "deadline",
      "deadline",
      "DEADLINE",
    ]);

    const link = screen.getByRole("link", { name: "https://example.com/deadline-doc" });
    expect(link.getAttribute("href")).toBe("https://example.com/deadline-doc");
    expect(container.textContent).toContain("*deadline*");
  });

  it("treats special regex characters strictly as literal substrings", () => {
    const text = rLiteral(String.raw`Price is 100%_off \*.+?[(^$] now`);
    const specials = ["%", "_", "\\", "*", ".", "+", "?", "[", "(", "^", "$"];

    for (const special of specials) {
      const { unmount } = render(<p data-testid="msg">{linkifyPlainText(text, special)}</p>);
      const marks = screen.getByTestId("msg").querySelectorAll('mark[data-search-match="true"]');
      expect(marks).toHaveLength(1);
      expect(marks[0]?.textContent).toBe(special);
      unmount();
    }
  });

  it("produces zero highlights when query is empty or whitespace-only", () => {
    const { container } = render(<p>{linkifyPlainText("Hello world", "   ")}</p>);
    expect(container.querySelectorAll("mark")).toHaveLength(0);
  });
});

function rLiteral(value: string): string {
  return value;
}

describe("ConversationSearchBar (US-34)", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("debounces search input by 250ms and treats empty/whitespace as no-op", () => {
    vi.useFakeTimers();
    const onQueryChange = vi.fn();
    const onDebouncedQueryChange = vi.fn();

    const { rerender } = render(
      <ConversationSearchBar
        query=""
        onQueryChange={onQueryChange}
        onDebouncedQueryChange={onDebouncedQueryChange}
        totalMatches={0}
        activeIndex={0}
        hasCompletedSearch={false}
        onPrevious={vi.fn()}
        onNext={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    const input = screen.getByRole("searchbox", { name: "Search in conversation" });
    fireEvent.change(input, { target: { value: "   " } });
    expect(onQueryChange).toHaveBeenCalledWith("   ");

    rerender(
      <ConversationSearchBar
        query="   "
        onQueryChange={onQueryChange}
        onDebouncedQueryChange={onDebouncedQueryChange}
        totalMatches={0}
        activeIndex={0}
        hasCompletedSearch={false}
        onPrevious={vi.fn()}
        onNext={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(onDebouncedQueryChange).toHaveBeenLastCalledWith("");

    rerender(
      <ConversationSearchBar
        query="deadline"
        onQueryChange={onQueryChange}
        onDebouncedQueryChange={onDebouncedQueryChange}
        totalMatches={0}
        activeIndex={0}
        hasCompletedSearch={false}
        onPrevious={vi.fn()}
        onNext={vi.fn()}
        onClose={vi.fn()}
      />,
    );
    onDebouncedQueryChange.mockClear();

    act(() => {
      vi.advanceTimersByTime(249);
    });
    expect(onDebouncedQueryChange).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(onDebouncedQueryChange).toHaveBeenCalledWith("deadline");
  });

  it("displays '1 of 3' counter and triggers Next/Previous stepping with 44px controls", () => {
    const onPrevious = vi.fn();
    const onNext = vi.fn();

    render(
      <ConversationSearchBar
        query="deadline"
        onQueryChange={vi.fn()}
        totalMatches={3}
        activeIndex={0}
        hasCompletedSearch={true}
        onPrevious={onPrevious}
        onNext={onNext}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByRole("status").textContent).toBe("1 of 3");

    const prevButton = screen.getByRole("button", { name: "Previous match" });
    const nextButton = screen.getByRole("button", { name: "Next match" });
    const closeButton = screen.getByRole("button", { name: "Close search" });

    expect(prevButton.hasAttribute("disabled")).toBe(false);
    expect(nextButton.hasAttribute("disabled")).toBe(false);
    expect(prevButton.className).toContain("min-h-11");
    expect(prevButton.className).toContain("min-w-11");
    expect(nextButton.className).toContain("min-h-11");
    expect(nextButton.className).toContain("min-w-11");
    expect(closeButton.className).toContain("min-h-11");
    expect(closeButton.className).toContain("min-w-11");

    fireEvent.click(nextButton);
    expect(onNext).toHaveBeenCalledTimes(1);

    fireEvent.click(prevButton);
    expect(onPrevious).toHaveBeenCalledTimes(1);
  });

  it("shows 'No matches found' and disables navigation when zero matches exist", () => {
    render(
      <ConversationSearchBar
        query="missing"
        onQueryChange={vi.fn()}
        totalMatches={0}
        activeIndex={0}
        hasCompletedSearch={true}
        onPrevious={vi.fn()}
        onNext={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByRole("status").textContent).toBe("No matches found");
    expect(screen.getByRole("button", { name: "Previous match" }).hasAttribute("disabled")).toBe(
      true,
    );
    expect(screen.getByRole("button", { name: "Next match" }).hasAttribute("disabled")).toBe(true);
  });

  it("renders error alert on 429 or network error and closes on Escape restoring focus", () => {
    const restoreBtn = createRef<HTMLButtonElement>();
    const onClose = vi.fn();

    render(
      <div>
        <button ref={restoreBtn} type="button">
          Toggle search
        </button>
        <ConversationSearchBar
          query="deadline"
          onQueryChange={vi.fn()}
          totalMatches={0}
          activeIndex={0}
          hasCompletedSearch={false}
          errorMessage="Too many attempts. Please wait a moment and try again."
          onPrevious={vi.fn()}
          onNext={vi.fn()}
          onClose={onClose}
          restoreFocusRef={restoreBtn}
        />
      </div>,
    );

    expect(screen.getByRole("alert").textContent).toContain("Too many attempts.");

    const input = screen.getByRole("searchbox", { name: "Search in conversation" });
    fireEvent.keyDown(input, { key: "Escape" });

    expect(onClose).toHaveBeenCalledTimes(1);
    expect(document.activeElement).toBe(restoreBtn.current);
  });

  it("navigates matches with Enter and Shift+Enter inside the search input", () => {
    const onNext = vi.fn();
    const onPrevious = vi.fn();
    render(
      <ConversationSearchBar
        query="deadline"
        onQueryChange={vi.fn()}
        totalMatches={3}
        activeIndex={1}
        hasCompletedSearch
        onPrevious={onPrevious}
        onNext={onNext}
        onClose={vi.fn()}
      />,
    );

    const input = screen.getByRole("searchbox", { name: "Search in conversation" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onNext).toHaveBeenCalledTimes(1);

    fireEvent.keyDown(input, { key: "Enter", shiftKey: true });
    expect(onPrevious).toHaveBeenCalledTimes(1);
  });
});
