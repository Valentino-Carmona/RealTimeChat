import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { EyeOff, Trash2 } from "lucide-react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ConversationActionMenu } from "@/features/conversations/components/ConversationActionMenu";

describe("ConversationActionMenu", () => {
  afterEach(() => {
    cleanup();
  });

  it("exposes WAI-ARIA menu attributes and WCAG 44x44px target classes", () => {
    render(
      <ConversationActionMenu
        triggerLabel="Conversation options"
        items={[
          { id: "hide", label: "Hide chat", icon: EyeOff, onSelect: vi.fn() },
          {
            id: "clear",
            label: "Clear chat",
            icon: Trash2,
            destructive: true,
            onSelect: vi.fn(),
          },
        ]}
      />,
    );

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    expect(trigger.getAttribute("aria-haspopup")).toBe("menu");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(trigger.className).toContain("min-h-11");
    expect(trigger.className).toContain("min-w-11");

    fireEvent.click(trigger);

    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    const menuId = trigger.getAttribute("aria-controls");
    expect(menuId).toBeTruthy();

    const menu = screen.getByRole("menu");
    expect(menu.getAttribute("id")).toBe(menuId);

    const items = screen.getAllByRole("menuitem");
    expect(items).toHaveLength(2);
    expect(items[0]?.textContent).toContain("Hide chat");
    expect(items[1]?.textContent).toContain("Clear chat");
    expect(items[0]?.className).toContain("min-h-11");
    expect(items[1]?.className).toContain("min-h-11");
  });

  it("supports ArrowDown, ArrowUp, Home, and End keyboard navigation", () => {
    render(
      <ConversationActionMenu
        triggerLabel="Conversation options"
        items={[
          { id: "hide", label: "Hide chat", onSelect: vi.fn() },
          { id: "mute", label: "Archive info", onSelect: vi.fn() },
          { id: "clear", label: "Clear chat", destructive: true, onSelect: vi.fn() },
        ]}
      />,
    );

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    trigger.focus();

    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    const items = screen.getAllByRole("menuitem");
    expect(document.activeElement).toBe(items[0]);

    fireEvent.keyDown(items[0]!, { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[1]);

    fireEvent.keyDown(items[1]!, { key: "End" });
    expect(document.activeElement).toBe(items[2]);

    fireEvent.keyDown(items[2]!, { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[0]);

    fireEvent.keyDown(items[0]!, { key: "ArrowUp" });
    expect(document.activeElement).toBe(items[2]);

    fireEvent.keyDown(items[2]!, { key: "Home" });
    expect(document.activeElement).toBe(items[0]);
  });

  it("dismisses on outside click without invoking any menu item", () => {
    const onHide = vi.fn();
    render(
      <div>
        <div data-testid="outside">Outside</div>
        <ConversationActionMenu
          triggerLabel="Conversation actions for Alice"
          items={[{ id: "hide", label: "Hide chat", onSelect: onHide }]}
        />
      </div>,
    );

    const trigger = screen.getByRole("button", { name: "Conversation actions for Alice" });
    fireEvent.click(trigger);
    expect(screen.getByRole("menu")).not.toBeNull();

    fireEvent.pointerDown(screen.getByTestId("outside"));
    expect(screen.queryByRole("menu")).toBeNull();
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(onHide).not.toHaveBeenCalled();
  });

  it("closes on Escape, prevents default and stops propagation, and restores focus to trigger", () => {
    const parentKeyDown = vi.fn();
    render(
      <div onKeyDown={parentKeyDown}>
        <ConversationActionMenu
          triggerLabel="Conversation options"
          items={[
            { id: "hide", label: "Hide chat", onSelect: vi.fn() },
            { id: "clear", label: "Clear chat", destructive: true, onSelect: vi.fn() },
          ]}
        />
      </div>,
    );

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    fireEvent.click(trigger);

    const menu = screen.getByRole("menu");
    const escapeEvent = new KeyboardEvent("keydown", {
      key: "Escape",
      bubbles: true,
      cancelable: true,
    });
    let dispatched = true;
    act(() => {
      dispatched = menu.dispatchEvent(escapeEvent);
    });

    expect(dispatched).toBe(false);
    expect(escapeEvent.defaultPrevented).toBe(true);
    expect(parentKeyDown).not.toHaveBeenCalled();
    expect(screen.queryByRole("menu")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("invokes onSelect, closes menu, and notifies onOpenChange", () => {
    const onClear = vi.fn();
    const onOpenChange = vi.fn();
    render(
      <ConversationActionMenu
        triggerLabel="Conversation options"
        onOpenChange={onOpenChange}
        items={[
          { id: "hide", label: "Hide chat", onSelect: vi.fn() },
          { id: "clear", label: "Clear chat", destructive: true, onSelect: onClear },
        ]}
      />,
    );

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    fireEvent.click(trigger);
    expect(onOpenChange).toHaveBeenLastCalledWith(true);

    fireEvent.click(screen.getByRole("menuitem", { name: "Clear chat" }));
    expect(onClear).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("menu")).toBeNull();
    expect(onOpenChange).toHaveBeenLastCalledWith(false);
  });

  it("skips disabled items during keyboard navigation and blocks disabled triggers", () => {
    const onSelect = vi.fn();
    const { rerender } = render(
      <ConversationActionMenu
        triggerLabel="Conversation options"
        items={[
          { id: "hide", label: "Hide chat", disabled: true, onSelect },
          { id: "clear", label: "Clear chat", destructive: true, onSelect: vi.fn() },
        ]}
      />,
    );

    const trigger = screen.getByRole("button", { name: "Conversation options" }) as HTMLButtonElement;
    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    expect(document.activeElement).toBe(screen.getByRole("menuitem", { name: "Clear chat" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Hide chat" }));
    expect(onSelect).not.toHaveBeenCalled();

    rerender(
      <ConversationActionMenu
        triggerLabel="Conversation options"
        disabled
        items={[{ id: "hide", label: "Hide chat", onSelect }]}
      />,
    );
    expect(trigger.disabled).toBe(true);
    fireEvent.click(trigger);
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("notifies onOpenChange(false) when unmounted while open", () => {
    const onOpenChange = vi.fn();
    const { unmount } = render(
      <ConversationActionMenu
        triggerLabel="Conversation options"
        onOpenChange={onOpenChange}
        items={[{ id: "hide", label: "Hide chat", onSelect: vi.fn() }]}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Conversation options" }));
    expect(onOpenChange).toHaveBeenLastCalledWith(true);

    unmount();
    expect(onOpenChange).toHaveBeenLastCalledWith(false);
  });
});
