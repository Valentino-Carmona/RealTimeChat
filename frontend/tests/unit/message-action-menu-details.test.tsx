import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MessageActionMenu } from "@/features/messaging/components/MessageActionMenu";

const OLD_TIMESTAMP = "2020-01-01T10:00:00.000Z";
const RECENT_TIMESTAMP = new Date().toISOString();

describe("MessageActionMenu — Message details (US-38)", () => {
  it("shows Message details on own non-deleted active-group message even after 15-minute window expires", () => {
    const onDetails = vi.fn();
    render(
      <MessageActionMenu
        isOwn={true}
        isDeleted={false}
        canModifyMessages={true}
        canReply={true}
        createdAt={OLD_TIMESTAMP}
        onReply={vi.fn()}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onDetails={onDetails}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Message actions" }));
    const detailsItem = screen.getByRole("menuitem", { name: "Message details" });
    expect(detailsItem).not.toBeNull();
    expect(screen.queryByRole("menuitem", { name: "Edit" })).toBeNull();
    expect(screen.queryByRole("menuitem", { name: "Delete" })).toBeNull();

    fireEvent.click(detailsItem);
    expect(onDetails).toHaveBeenCalledTimes(1);
  });

  it("shows Message details trigger even when reply, edit, and delete are unavailable (old message, no reply)", () => {
    render(
      <MessageActionMenu
        isOwn={true}
        isDeleted={false}
        canModifyMessages={true}
        canReply={false}
        createdAt={OLD_TIMESTAMP}
        onDetails={vi.fn()}
      />,
    );

    const trigger = screen.getByRole("button", { name: "Message actions" });
    expect(trigger).not.toBeNull();
    fireEvent.click(trigger);
    expect(screen.getByRole("menuitem", { name: "Message details" })).not.toBeNull();
  });

  it("does not show Message details on DMs or when onDetails is omitted", () => {
    render(
      <MessageActionMenu
        isOwn={true}
        isDeleted={false}
        canModifyMessages={true}
        canReply={true}
        createdAt={RECENT_TIMESTAMP}
        onReply={vi.fn()}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Message actions" }));
    expect(screen.queryByRole("menuitem", { name: "Message details" })).toBeNull();
  });

  it("does not show Message details on other members' messages", () => {
    render(
      <MessageActionMenu
        isOwn={false}
        isDeleted={false}
        canModifyMessages={true}
        canReply={true}
        createdAt={RECENT_TIMESTAMP}
        onReply={vi.fn()}
        onDetails={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Message actions" }));
    expect(screen.queryByRole("menuitem", { name: "Message details" })).toBeNull();
  });

  it("does not show Message details on deleted messages", () => {
    render(
      <MessageActionMenu
        isOwn={true}
        isDeleted={true}
        canModifyMessages={true}
        canReply={true}
        createdAt={RECENT_TIMESTAMP}
        onReply={vi.fn()}
        onDetails={vi.fn()}
      />,
    );

    expect(screen.queryByRole("button", { name: "Message actions" })).toBeNull();
  });

  it("does not show Message details in departed read-only groups", () => {
    render(
      <MessageActionMenu
        isOwn={true}
        isDeleted={false}
        canModifyMessages={false}
        canReply={false}
        createdAt={RECENT_TIMESTAMP}
        onDetails={vi.fn()}
      />,
    );

    expect(screen.queryByRole("button", { name: "Message actions" })).toBeNull();
  });

  it("supports ArrowDown/ArrowUp/Escape keyboard navigation and closes on outside click", () => {
    render(
      <MessageActionMenu
        isOwn={true}
        isDeleted={false}
        canModifyMessages={true}
        canReply={true}
        createdAt={RECENT_TIMESTAMP}
        onReply={vi.fn()}
        onDetails={vi.fn()}
      />,
    );

    const trigger = screen.getByRole("button", { name: "Message actions" });
    fireEvent.click(trigger);
    const menu = screen.getByRole("menu", { name: "Message actions" });
    const reply = screen.getByRole("menuitem", { name: "Reply" });
    const details = screen.getByRole("menuitem", { name: "Message details" });

    expect(document.activeElement).toBe(reply);
    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(document.activeElement).toBe(details);
    fireEvent.keyDown(menu, { key: "ArrowUp" });
    expect(document.activeElement).toBe(reply);
    fireEvent.keyDown(menu, { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    expect(document.activeElement).toBe(trigger);

    fireEvent.click(trigger);
    expect(screen.getByRole("menu")).not.toBeNull();
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("menu")).toBeNull();
  });
});
