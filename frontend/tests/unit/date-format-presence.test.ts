import "@testing-library/jest-dom/vitest";
import { render, screen } from "@testing-library/react";
import { createElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { toConversationSummary } from "@/features/conversations/api";
import {
  formatLastSeenLabel,
  formatRelativeDateTime,
} from "@/features/messaging/date-format";
import { ConversationPanel } from "@/features/shell/components/ConversationPanel";
import type { ConversationSummary } from "@/features/shell/conversation-data";

describe("formatRelativeDateTime and formatLastSeenLabel", () => {
  it("formats Today, Yesterday, and older dates in 24-hour local format", () => {
    const now = new Date(2026, 11, 30, 18, 45, 0);
    const today = new Date(2026, 11, 30, 9, 5, 0);
    const yesterday = new Date(2026, 11, 29, 23, 59, 0);
    const earlier = new Date(2026, 11, 21, 14, 5, 0);

    expect(formatRelativeDateTime(today, now)).toBe("Today, 09:05");
    expect(formatRelativeDateTime(yesterday, now)).toBe("Yesterday, 23:59");
    expect(formatRelativeDateTime(earlier, now)).toBe("21 December 2026, 14:05");

    expect(formatLastSeenLabel(today, now)).toBe("Last seen Today, 09:05");
    expect(formatLastSeenLabel(yesterday, now)).toBe("Last seen Yesterday, 23:59");
    expect(formatLastSeenLabel(earlier, now)).toBe("Last seen 21 December 2026, 14:05");
  });
});

describe("toConversationSummary partnerPresence mapping", () => {
  it("maps partner_presence for DMs and keeps null for blocked DMs or groups", () => {
    const dmOnline = toConversationSummary({
      id: "dm-1",
      type: "dm",
      title: "Elena",
      partner: { id: "u-elena", display_name: "Elena", username: "elena" },
      created_at: "2026-12-30T10:00:00Z",
      last_message_at: null,
      effective_activity_at: "2026-12-30T10:00:00Z",
      last_message_preview: null,
      last_message_sender_id: null,
      unread_count: 0,
      first_unread_seq: null,
      last_read_seq: null,
      partner_presence: { is_online: true, last_seen_at: null },
    });
    expect(dmOnline.partnerPresence).toEqual({ isOnline: true, lastSeenAt: null });

    const dmOffline = toConversationSummary({
      id: "dm-2",
      type: "dm",
      title: "Marco",
      partner: { id: "u-marco", display_name: "Marco", username: "marco" },
      created_at: "2026-12-30T10:00:00Z",
      last_message_at: null,
      effective_activity_at: "2026-12-30T10:00:00Z",
      last_message_preview: null,
      last_message_sender_id: null,
      unread_count: 0,
      first_unread_seq: null,
      last_read_seq: null,
      partner_presence: { is_online: false, last_seen_at: "2026-12-30T12:00:00Z" },
    });
    expect(dmOffline.partnerPresence).toEqual({
      isOnline: false,
      lastSeenAt: "2026-12-30T12:00:00Z",
    });

    const dmBlocked = toConversationSummary({
      id: "dm-3",
      type: "dm",
      title: "Blocked",
      partner: { id: "u-blk", display_name: "Blocked", username: "blocked" },
      created_at: "2026-12-30T10:00:00Z",
      last_message_at: null,
      effective_activity_at: "2026-12-30T10:00:00Z",
      last_message_preview: null,
      last_message_sender_id: null,
      unread_count: 0,
      first_unread_seq: null,
      last_read_seq: null,
      partner_presence: null,
    });
    expect(dmBlocked.partnerPresence).toBeNull();
  });
});

describe("ConversationPanel 3-line DM header stack", () => {
  const baseDm: ConversationSummary = {
    id: "dm-1",
    type: "dm",
    title: "Elena",
    partnerId: "u-elena",
    partnerUsername: "elena",
  };

  it("renders display_name, Online, and @username when partner is online", () => {
    render(
      createElement(ConversationPanel, {
        conversation: {
          ...baseDm,
          partnerPresence: { isOnline: true, lastSeenAt: null },
        },
        onOpenProfile: vi.fn(),
      }),
    );

    expect(screen.getByRole("button", { name: "View profile for Elena" })).toBeInTheDocument();
    expect(screen.getByText("Online")).toBeInTheDocument();
    expect(screen.getByText("@elena")).toBeInTheDocument();
  });

  it("renders Last seen label when partner is offline with lastSeenAt", () => {
    const yesterday = new Date(Date.now() - 24 * 60 * 60 * 1000);
    render(
      createElement(ConversationPanel, {
        conversation: {
          ...baseDm,
          partnerPresence: { isOnline: false, lastSeenAt: yesterday.toISOString() },
        },
      }),
    );

    expect(screen.getByText(/^Last seen /)).toBeInTheDocument();
    expect(screen.getByText("@elena")).toBeInTheDocument();
  });

  it("collapses line 2 when partnerPresence is null (blocked)", () => {
    render(
      createElement(ConversationPanel, {
        conversation: {
          ...baseDm,
          partnerPresence: null,
        },
      }),
    );

    expect(screen.queryByText("Online")).not.toBeInTheDocument();
    expect(screen.queryByText(/^Last seen /)).not.toBeInTheDocument();
    expect(screen.getByText("@elena")).toBeInTheDocument();
  });

  it("collapses line 2 when partner is offline with no prior disconnect timestamp", () => {
    render(
      createElement(ConversationPanel, {
        conversation: {
          ...baseDm,
          partnerPresence: { isOnline: false, lastSeenAt: null },
        },
      }),
    );

    expect(screen.queryByText("Online")).not.toBeInTheDocument();
    expect(screen.queryByText(/^Last seen /)).not.toBeInTheDocument();
    expect(screen.getByText("@elena")).toBeInTheDocument();
  });

  it("never renders Online or Last seen in group headers", () => {
    render(
      createElement(ConversationPanel, {
        conversation: {
          id: "grp-1",
          type: "group",
          title: "Core Team",
          activeMemberCount: 3,
          membershipStatus: "active",
          partnerPresence: { isOnline: true, lastSeenAt: null },
        },
      }),
    );

    expect(screen.getByText("3 members")).toBeInTheDocument();
    expect(screen.queryByText("Online")).not.toBeInTheDocument();
    expect(screen.queryByText(/^Last seen /)).not.toBeInTheDocument();
  });
});
