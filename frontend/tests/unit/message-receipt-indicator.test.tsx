import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MessageBubble } from "@/features/messaging/components/MessageBubble";
import { MessageReceiptIndicator } from "@/features/messaging/components/MessageReceiptIndicator";
import type { UserMessageFeedItem } from "@/features/messaging/types";

function makeMessage(overrides: Partial<UserMessageFeedItem> = {}): UserMessageFeedItem {
  return {
    kind: "user_message",
    id: "msg-1",
    seq: 1,
    senderId: "user-a",
    senderDisplayName: "Alice",
    body: "Hello world",
    createdAt: "2026-12-30T14:05:00Z",
    receiptStatus: "sent",
    ...overrides,
  };
}

describe("MessageReceiptIndicator", () => {
  it("renders a single check icon with accessible label and tooltip for sent", () => {
    render(<MessageReceiptIndicator status="sent" />);

    const indicator = screen.getByRole("img", { name: "Sent" });
    expect(indicator).toHaveAttribute("title", "Sent");
    expect(indicator).toHaveAttribute("data-receipt-status", "sent");
    expect(indicator.className).toContain("text-bubble-own-meta");

    const svg = indicator.querySelector("svg");
    expect(svg).not.toBeNull();
    expect(svg?.classList.contains("lucide-check")).toBe(true);
    expect(svg?.classList.contains("lucide-check-check")).toBe(false);
  });

  it("renders a muted double check icon with accessible label and tooltip for delivered", () => {
    render(<MessageReceiptIndicator status="delivered" />);

    const indicator = screen.getByRole("img", { name: "Delivered" });
    expect(indicator).toHaveAttribute("title", "Delivered");
    expect(indicator).toHaveAttribute("data-receipt-status", "delivered");
    expect(indicator.className).toContain("text-bubble-own-meta");

    const svg = indicator.querySelector("svg");
    expect(svg).not.toBeNull();
    expect(svg?.classList.contains("lucide-check-check")).toBe(true);
  });

  it("renders an accent-highlighted double check icon with non-color stroke weight for read", () => {
    render(<MessageReceiptIndicator status="read" />);

    const indicator = screen.getByRole("img", { name: "Read" });
    expect(indicator).toHaveAttribute("title", "Read");
    expect(indicator).toHaveAttribute("data-receipt-status", "read");
    expect(indicator.className).toContain("text-receipt-read");

    const svg = indicator.querySelector("svg");
    expect(svg).not.toBeNull();
    expect(svg?.classList.contains("lucide-check-check")).toBe(true);
    expect(svg?.getAttribute("stroke-width")).toBe("2.25");
  });
});

describe("MessageBubble receipt integration", () => {
  it("renders receipt indicator on own non-deleted bubbles", () => {
    render(
      <MessageBubble
        item={makeMessage({ receiptStatus: "read" })}
        isOwn
        showSenderName={false}
      />,
    );

    expect(screen.getByRole("img", { name: "Read" })).toBeInTheDocument();
  });

  it("suppresses receipt indicator on other participants' bubbles", () => {
    render(
      <MessageBubble
        item={makeMessage({ senderId: "user-b", receiptStatus: "read" })}
        isOwn={false}
        showSenderName
      />,
    );

    expect(screen.queryByRole("img", { name: "Sent" })).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Delivered" })).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Read" })).not.toBeInTheDocument();
  });

  it("suppresses receipt indicator on own deleted bubbles", () => {
    render(
      <MessageBubble
        item={makeMessage({
          isDeleted: true,
          body: "This message was deleted",
          receiptStatus: "read",
        })}
        isOwn
        showSenderName={false}
      />,
    );

    expect(screen.queryByRole("img", { name: "Sent" })).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Delivered" })).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Read" })).not.toBeInTheDocument();
  });

  it("suppresses receipt indicator when receiptStatus is null or undefined", () => {
    render(
      <MessageBubble
        item={makeMessage({ receiptStatus: null })}
        isOwn
        showSenderName={false}
      />,
    );

    expect(screen.queryByRole("img", { name: "Sent" })).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Delivered" })).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Read" })).not.toBeInTheDocument();
  });
});
