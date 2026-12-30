import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MessageDetailsDrawer } from "@/features/messaging/components/MessageDetailsDrawer";
import { formatRelativeDateTime } from "@/features/messaging/date-format";
import type { MessageDetailsResponse, UserMessageFeedItem } from "@/features/messaging/types";
import { ApiError } from "@/lib/api-client";

const mockApiRequest = vi.fn();

vi.mock("@/lib/api-client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api-client")>("@/lib/api-client");
  return {
    ...actual,
    apiRequest: (...args: unknown[]) => mockApiRequest(...args),
  };
});

function makeMessage(overrides: Partial<UserMessageFeedItem> = {}): UserMessageFeedItem {
  return {
    kind: "user_message",
    id: "msg-1",
    seq: 5,
    senderId: "user-a",
    senderDisplayName: "Alice",
    body: "Hello team!",
    createdAt: "2026-12-30T14:00:00Z",
    receiptStatus: "delivered",
    ...overrides,
  };
}

function renderWithQueryClient(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  const result = render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
  return { queryClient, ...result };
}

describe("MessageDetailsDrawer (US-38)", () => {
  afterEach(() => {
    mockApiRequest.mockReset();
  });

  it("renders Read by with formatRelativeDateTime and Not yet read sections", async () => {
    const readAt = "2026-12-30T14:05:12Z";
    const details: MessageDetailsResponse = {
      message_id: "msg-1",
      conversation_id: "conv-1",
      receipt_status: "delivered",
      read_by: [
        {
          user_id: "user-b",
          display_name: "Elena",
          username: "elena",
          read_at: readAt,
        },
      ],
      unread_by: [
        {
          user_id: "user-c",
          display_name: "Marco",
          username: "marco",
        },
      ],
    };
    mockApiRequest.mockResolvedValueOnce(details);

    renderWithQueryClient(
      <MessageDetailsDrawer
        open={true}
        conversationId="conv-1"
        message={makeMessage()}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Elena")).not.toBeNull();
    });

    expect(screen.getByRole("dialog", { name: "Message details" })).not.toBeNull();
    expect(screen.getByText("Read by")).not.toBeNull();
    expect(screen.getByText("Not yet read")).not.toBeNull();
    expect(screen.getByText("@elena")).not.toBeNull();
    expect(screen.getByText(formatRelativeDateTime(readAt))).not.toBeNull();
    expect(screen.getByText("Marco")).not.toBeNull();
    expect(screen.getByText("@marco")).not.toBeNull();
  });

  it("shows solo-member honest empty state when both read_by and unread_by are empty", async () => {
    const details: MessageDetailsResponse = {
      message_id: "msg-1",
      conversation_id: "conv-1",
      receipt_status: "sent",
      read_by: [],
      unread_by: [],
    };
    mockApiRequest.mockResolvedValueOnce(details);

    renderWithQueryClient(
      <MessageDetailsDrawer
        open={true}
        conversationId="conv-1"
        message={makeMessage({ receiptStatus: "sent" })}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(
        screen.getByText("No other active members are eligible to read this message."),
      ).not.toBeNull();
    });
  });

  it("shows deleted-message state when backend returns 409 message_already_deleted", async () => {
    mockApiRequest.mockRejectedValueOnce(
      new ApiError({
        message: "This message was already deleted.",
        status: 409,
        code: "message_already_deleted",
      }),
    );

    renderWithQueryClient(
      <MessageDetailsDrawer
        open={true}
        conversationId="conv-1"
        message={makeMessage()}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("This message was deleted.")).not.toBeNull();
    });
  });

  it("renders alert on 429 rate_limited error", async () => {
    mockApiRequest.mockRejectedValueOnce(
      new ApiError({
        message: "Too many requests. Please try again later.",
        status: 429,
        code: "rate_limited",
      }),
    );

    renderWithQueryClient(
      <MessageDetailsDrawer
        open={true}
        conversationId="conv-1"
        message={makeMessage()}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      const alert = screen.getByRole("alert");
      expect(alert.textContent).toContain("Too many requests. Please try again later.");
    });
  });

  it("closes on Escape and restores focus without bubbling", async () => {
    mockApiRequest.mockResolvedValueOnce({
      message_id: "msg-1",
      conversation_id: "conv-1",
      receipt_status: "sent",
      read_by: [],
      unread_by: [],
    } satisfies MessageDetailsResponse);

    const onClose = vi.fn();
    const outerKeyDown = vi.fn();
    window.addEventListener("keydown", outerKeyDown);

    try {
      const trigger = document.createElement("button");
      trigger.textContent = "Open trigger";
      document.body.appendChild(trigger);
      trigger.focus();

      const { rerender } = renderWithQueryClient(
        <MessageDetailsDrawer
          open={true}
          conversationId="conv-1"
          message={makeMessage()}
          restoreFocusRef={{ current: trigger }}
          onClose={onClose}
        />,
      );

      await waitFor(() => {
        expect(screen.getByRole("button", { name: "Close message details" })).not.toBeNull();
      });

      fireEvent.keyDown(window, { key: "Escape" });
      expect(onClose).toHaveBeenCalledTimes(1);

      rerender(
        <QueryClientProvider client={new QueryClient()}>
          <MessageDetailsDrawer
            open={false}
            conversationId="conv-1"
            message={null}
            restoreFocusRef={{ current: trigger }}
            onClose={onClose}
          />
        </QueryClientProvider>,
      );

      expect(document.activeElement).toBe(trigger);
      trigger.remove();
    } finally {
      window.removeEventListener("keydown", outerKeyDown);
    }
  });

  it("traps Tab focus within the drawer and closes on backdrop mousedown only", async () => {
    mockApiRequest.mockResolvedValueOnce({
      message_id: "msg-1",
      conversation_id: "conv-1",
      receipt_status: "delivered",
      read_by: [],
      unread_by: [
        { user_id: "user-c", display_name: "Marco", username: "marco" },
      ],
    } satisfies MessageDetailsResponse);

    const onClose = vi.fn();
    renderWithQueryClient(
      <MessageDetailsDrawer
        open={true}
        conversationId="conv-1"
        message={makeMessage()}
        onClose={onClose}
      />,
    );

    const closeBtn = await screen.findByRole("button", { name: "Close message details" });
    await waitFor(() => {
      expect(screen.getByText("No one has read this message yet.")).not.toBeNull();
    });

    const dialog = screen.getByRole("dialog", { name: "Message details" });
    closeBtn.focus();
    fireEvent.keyDown(dialog, { key: "Tab" });
    expect(document.activeElement).toBe(closeBtn);
    fireEvent.keyDown(dialog, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(closeBtn);

    // Non-Escape key on window is ignored.
    fireEvent.keyDown(window, { key: "Enter" });
    expect(onClose).not.toHaveBeenCalled();

    // Clicking inside dialog does not close.
    fireEvent.mouseDown(dialog);
    expect(onClose).not.toHaveBeenCalled();

    // Clicking backdrop closes.
    const backdrop = dialog.parentElement as HTMLElement;
    fireEvent.mouseDown(backdrop);
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders Everyone has read message when unread_by is empty and ignores composing Escape", async () => {
    mockApiRequest.mockResolvedValueOnce({
      message_id: "msg-1",
      conversation_id: "conv-1",
      receipt_status: "read",
      read_by: [
        {
          user_id: "user-b",
          display_name: "Elena",
          username: "elena",
          read_at: "2026-12-30T14:05:12Z",
        },
      ],
      unread_by: [],
    } satisfies MessageDetailsResponse);

    const onClose = vi.fn();
    renderWithQueryClient(
      <MessageDetailsDrawer
        open={true}
        conversationId="conv-1"
        message={makeMessage({ receiptStatus: "read" })}
        onClose={onClose}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Everyone has read this message.")).not.toBeNull();
    });

    fireEvent.keyDown(window, { key: "Escape", isComposing: true });
    expect(onClose).not.toHaveBeenCalled();
  });
});
