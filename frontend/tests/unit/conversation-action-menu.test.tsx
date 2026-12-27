import { fireEvent, render, screen } from "@testing-library/react";
import { EyeOff, Trash2 } from "lucide-react";
import { describe, expect, it, vi } from "vitest";
import { ConversationActionMenu } from "@/features/conversations/components/ConversationActionMenu";

describe("ConversationActionMenu", () => {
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
    expect(trigger).toHaveAttribute("aria-haspopup", "menu");
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(trigger.className).toContain("min-h-11");
    expect(trigger.className).toContain("min-w-11");

    fireEvent.click(trigger);

    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const menuId = trigger.getAttribute("aria-controls");
    expect(menuId).toBeTruthy();

    const menu = screen.getByRole("menu");
    expect(menu).toHaveAttribute("id", menuId);

    const items = screen.getAllByRole("menuitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Hide chat");
    expect(items[1]).toHaveTextContent("Clear chat");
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
    expect(items[0]).toHaveFocus();

    fireEvent.keyDown(items[0]!, { key: "ArrowDown" });
    expect(items[1]).toHaveFocus();

    fireEvent.keyDown(items[1]!, { key: "End" });
    expect(items[2]).toHaveFocus();

    fireEvent.keyDown(items[2]!, { key: "ArrowDown" });
    expect(items[0]).toHaveFocus();

    fireEvent.keyDown(items[0]!, { key: "ArrowUp" });
    expect(items[2]).toHaveFocus();

    fireEvent.keyDown(items[2]!, { key: "Home" });
    expect(items[0]).toHaveFocus();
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
    expect(screen.getByRole("menu")).toBeInTheDocument();

    fireEvent.pointerDown(screen.getByTestId("outside"));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveAttribute("aria-expanded", "false");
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
    const dispatched = menu.dispatchEvent(escapeEvent);

    expect(dispatched).toBe(false);
    expect(escapeEvent.defaultPrevented).toBe(true);
    expect(parentKeyDown).not.toHaveBeenCalled();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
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
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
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

    const trigger = screen.getByRole("button", { name: "Conversation options" });
    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    expect(screen.getByRole("menuitem", { name: "Clear chat" })).toHaveFocus();
    fireEvent.click(screen.getByRole("menuitem", { name: "Hide chat" }));
    expect(onSelect).not.toHaveBeenCalled();

    rerender(
      <ConversationActionMenu
        triggerLabel="Conversation options"
        disabled
        items={[{ id: "hide", label: "Hide chat", onSelect }]}
      />,
    );
    expect(trigger).toBeDisabled();
    fireEvent.click(trigger);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });
});
