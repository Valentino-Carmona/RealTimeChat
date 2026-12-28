import { createRef } from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DeleteMessageDialog } from "@/features/messaging/components/DeleteMessageDialog";
import { InlineMessageEditor } from "@/features/messaging/components/InlineMessageEditor";
import { MessageActionMenu } from "@/features/messaging/components/MessageActionMenu";
import { MessageBubble } from "@/features/messaging/components/MessageBubble";
import { ConversationPanel } from "@/features/shell/components/ConversationPanel";
import { useDraftStore } from "@/features/messaging/draft-store";
import type { UserMessageFeedItem } from "@/features/messaging/types";
import { ApiError } from "@/lib/api-client";

function makeMessage(overrides: Partial<UserMessageFeedItem> = {}): UserMessageFeedItem {
  return {
    kind: "user_message",
    id: "msg-1",
    seq: 1,
    senderId: "user-alice",
    senderDisplayName: "Alice",
    body: "Original message",
    createdAt: new Date(Date.now() - 2 * 60 * 1000).toISOString(),
    editedAt: null,
    isDeleted: false,
    deletedAt: null,
    quotedMessage: null,
    ...overrides,
  };
}

describe("MessageActionMenu (US-31)", () => {
  it("shows Edit for own non-deleted message within 15 min when canModifyMessages=true", () => {
    const onEdit = vi.fn();
    render(
      <MessageActionMenu
        isOwn
        isDeleted={false}
        canModifyMessages
        createdAt={new Date(Date.now() - 5 * 60 * 1000).toISOString()}
        onEdit={onEdit}
      />,
    );

    const trigger = screen.getByRole("button", { name: "Message actions" });
    expect(trigger.className).toContain("min-h-11");
    expect(trigger.className).toContain("min-w-11");

    fireEvent.click(trigger);
    const editItem = screen.getByRole("menuitem", { name: "Edit" });
    expect(editItem).toBeTruthy();

    fireEvent.click(editItem);
    expect(onEdit).toHaveBeenCalledTimes(1);
  });

  it("evaluates the 15-minute window dynamically on menu open", () => {
    vi.useFakeTimers();
    try {
      const createdAt = "2026-12-28T14:00:00.000Z";
      vi.setSystemTime(new Date("2026-12-28T14:14:55.000Z"));

      render(
        <MessageActionMenu
          isOwn
          isDeleted={false}
          canModifyMessages
          createdAt={createdAt}
          onEdit={vi.fn()}
        />,
      );

      // Advance past 15 minutes AFTER mount, before opening the menu.
      vi.setSystemTime(new Date("2026-12-28T14:15:05.000Z"));
      const trigger = screen.queryByRole("button", { name: "Message actions" });
      if (trigger) {
        fireEvent.click(trigger);
        expect(screen.queryByRole("menuitem", { name: "Edit" })).toBeNull();
      } else {
        expect(trigger).toBeNull();
      }
    } finally {
      vi.useRealTimers();
    }
  });

  it("hides Edit for non-authors or when canModifyMessages is false", () => {
    const { rerender } = render(
      <MessageActionMenu
        isOwn={false}
        isDeleted={false}
        canModifyMessages
        createdAt={new Date().toISOString()}
        onEdit={vi.fn()}
      />,
    );
    expect(screen.queryByRole("button", { name: "Message actions" })).toBeNull();

    rerender(
      <MessageActionMenu
        isOwn
        isDeleted={false}
        canModifyMessages={false}
        createdAt={new Date().toISOString()}
        onEdit={vi.fn()}
      />,
    );
    expect(screen.queryByRole("button", { name: "Message actions" })).toBeNull();
  });

  it("supports keyboard Escape closing menu and restoring focus to trigger without bubbling", () => {
    const onParentEscape = vi.fn();
    render(
      <div onKeyDown={onParentEscape}>
        <MessageActionMenu
          isOwn
          isDeleted={false}
          canModifyMessages
          createdAt={new Date().toISOString()}
          onEdit={vi.fn()}
        />
      </div>,
    );

    const trigger = screen.getByRole("button", { name: "Message actions" });
    fireEvent.click(trigger);

    const menu = screen.getByRole("menu");
    fireEvent.keyDown(menu, { key: "Escape" });

    expect(screen.queryByRole("menu")).toBeNull();
    expect(document.activeElement).toBe(trigger);
    expect(onParentEscape).not.toHaveBeenCalled();
  });
});

describe("InlineMessageEditor (US-31)", () => {
  it("pre-fills text, treats identical trimmed text as no-op, and leaves main composer draft intact", async () => {
    useDraftStore.getState().setDraft("conv-1", "unrelated main draft");
    const onSave = vi.fn().mockResolvedValue(undefined);
    const onCancel = vi.fn();

    render(
      <InlineMessageEditor
        initialBody="Original message"
        onSave={onSave}
        onCancel={onCancel}
      />,
    );

    const textbox = screen.getByRole("textbox", { name: "Edit message" }) as HTMLTextAreaElement;
    expect(textbox.value).toBe("Original message");

    fireEvent.change(textbox, { target: { value: "  Original message  " } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(onSave).not.toHaveBeenCalled();
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(useDraftStore.getState().drafts["conv-1"]).toBe("unrelated main draft");
  });

  it("submits on Enter, allows Shift+Enter newline, and cancels on Escape without bubbling", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    const onCancel = vi.fn();
    const onParentEscape = vi.fn();

    render(
      <div onKeyDown={onParentEscape}>
        <InlineMessageEditor
          initialBody="Hello"
          onSave={onSave}
          onCancel={onCancel}
        />
      </div>,
    );

    const textbox = screen.getByRole("textbox", { name: "Edit message" });

    // Shift+Enter does not save.
    fireEvent.keyDown(textbox, { key: "Enter", shiftKey: true });
    expect(onSave).not.toHaveBeenCalled();

    // Enter with valid changed text saves.
    fireEvent.change(textbox, { target: { value: "Updated hello" } });
    fireEvent.keyDown(textbox, { key: "Enter" });
    await waitFor(() => {
      expect(onSave).toHaveBeenCalledWith("Updated hello");
    });

    // Escape cancels cleanly without bubbling to parent.
    onParentEscape.mockClear();
    fireEvent.keyDown(textbox, { key: "Escape" });
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onParentEscape).not.toHaveBeenCalled();
  });

  it("disables Save for blank text, caps at 2,000 code points, and rejects media paste", () => {
    const onMediaRejected = vi.fn();
    render(
      <InlineMessageEditor
        initialBody="Start"
        onSave={vi.fn()}
        onCancel={vi.fn()}
        onMediaRejected={onMediaRejected}
      />,
    );

    const textbox = screen.getByRole("textbox", { name: "Edit message" }) as HTMLTextAreaElement;
    const saveButton = screen.getByRole("button", { name: "Save" }) as HTMLButtonElement;

    fireEvent.change(textbox, { target: { value: "   \n  " } });
    expect(saveButton.disabled).toBe(true);

    const longText = "a".repeat(2050);
    fireEvent.change(textbox, { target: { value: longText } });
    expect(textbox.value.length).toBe(2000);
    expect(screen.getByText("Maximum 2,000 characters reached.")).toBeTruthy();

    fireEvent.paste(textbox, {
      clipboardData: {
        files: [new File(["img"], "photo.png", { type: "image/png" })],
        items: [{ kind: "file", type: "image/png" }],
        getData: () => "",
      },
    });
    expect(onMediaRejected).toHaveBeenCalledTimes(1);
  });

  it("renders inline role=alert error on failed save and preserves edited draft text", async () => {
    const onSave = vi.fn().mockRejectedValue(
      new ApiError({
        status: 409,
        code: "message_window_expired",
        message: "The 15-minute window to edit or delete this message has passed.",
      }),
    );

    render(
      <InlineMessageEditor
        initialBody="Old"
        onSave={onSave}
        onCancel={vi.fn()}
      />,
    );

    const textbox = screen.getByRole("textbox", { name: "Edit message" }) as HTMLTextAreaElement;
    fireEvent.change(textbox, { target: { value: "Late change" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(
      "The 15-minute window to edit or delete this message has passed.",
    );
    expect(textbox.value).toBe("Late change");
  });
});

describe("MessageBubble Edited label (US-31)", () => {
  it("shows subtle Edited label when editedAt is set and hides it otherwise", () => {
    const { rerender } = render(
      <MessageBubble
        item={makeMessage({ editedAt: null })}
        isOwn
        showSenderName={false}
      />,
    );
    expect(screen.queryByText("Edited")).toBeNull();

    rerender(
      <MessageBubble
        item={makeMessage({ editedAt: "2026-12-28T14:05:00Z" })}
        isOwn
        showSenderName={false}
      />,
    );
    expect(screen.getByText("Edited")).toBeTruthy();
  });
});

describe("MessageActionMenu Delete action (US-32)", () => {
  it("shows Delete for own non-deleted message within 15 min when onDelete is provided", () => {
    const onDelete = vi.fn();
    render(
      <MessageActionMenu
        isOwn
        isDeleted={false}
        canModifyMessages
        createdAt={new Date(Date.now() - 5 * 60 * 1000).toISOString()}
        onEdit={vi.fn()}
        onDelete={onDelete}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Message actions" }));
    const deleteItem = screen.getByRole("menuitem", { name: "Delete" });
    expect(deleteItem).toBeTruthy();

    fireEvent.click(deleteItem);
    expect(onDelete).toHaveBeenCalledTimes(1);
  });

  it("hides Delete after 15 minutes when evaluated on menu open", () => {
    vi.useFakeTimers();
    try {
      const createdAt = "2026-12-28T14:00:00.000Z";
      vi.setSystemTime(new Date("2026-12-28T14:14:55.000Z"));
      render(
        <MessageActionMenu
          isOwn
          isDeleted={false}
          canModifyMessages
          createdAt={createdAt}
          onDelete={vi.fn()}
        />,
      );

      vi.setSystemTime(new Date("2026-12-28T14:15:05.000Z"));
      const trigger = screen.queryByRole("button", { name: "Message actions" });
      if (trigger) {
        fireEvent.click(trigger);
        expect(screen.queryByRole("menuitem", { name: "Delete" })).toBeNull();
      } else {
        expect(trigger).toBeNull();
      }
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("DeleteMessageDialog (US-32)", () => {
  it("traps focus between Cancel and Delete, restores focus on Escape/Cancel/backdrop without bubbling, and confirms deletion", () => {
    const restoreFocusRef = createRef<HTMLButtonElement>();
    const onCancel = vi.fn();
    const onConfirm = vi.fn();
    const onParentEscape = vi.fn();

    const { rerender } = render(
      <div onKeyDown={onParentEscape}>
        <button ref={restoreFocusRef} type="button">
          Trigger
        </button>
        <DeleteMessageDialog
          open
          isPending={false}
          errorMessage={null}
          restoreFocusRef={restoreFocusRef}
          onCancel={onCancel}
          onConfirm={onConfirm}
        />
      </div>,
    );

    const dialog = screen.getByRole("alertdialog");
    expect(screen.getByText("Delete message?")).toBeTruthy();
    expect(
      screen.getByText("This message will be permanently deleted for everyone in this conversation."),
    ).toBeTruthy();

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    const confirmButton = screen.getByRole("button", { name: "Delete" });
    expect(cancelButton.className).toContain("min-h-11");
    expect(confirmButton.className).toContain("min-h-11");
    expect(document.activeElement).toBe(cancelButton);

    // Focus trap forward & backward.
    fireEvent.keyDown(dialog, { key: "Tab" });
    expect(document.activeElement).toBe(confirmButton);
    fireEvent.keyDown(dialog, { key: "Tab" });
    expect(document.activeElement).toBe(cancelButton);
    fireEvent.keyDown(dialog, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(confirmButton);

    // Escape calls onCancel without bubbling to parent.
    onParentEscape.mockClear();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onParentEscape).not.toHaveBeenCalled();

    // Backdrop click calls onCancel.
    fireEvent.click(screen.getByTestId("delete-message-dialog-backdrop"));
    expect(onCancel).toHaveBeenCalledTimes(2);

    // Confirm click invokes onConfirm.
    fireEvent.click(confirmButton);
    expect(onConfirm).toHaveBeenCalledTimes(1);

    // Closing restores focus to trigger.
    rerender(
      <div onKeyDown={onParentEscape}>
        <button ref={restoreFocusRef} type="button">
          Trigger
        </button>
        <DeleteMessageDialog
          open={false}
          isPending={false}
          errorMessage={null}
          restoreFocusRef={restoreFocusRef}
          onCancel={onCancel}
          onConfirm={onConfirm}
        />
      </div>,
    );
    expect(document.activeElement).toBe(restoreFocusRef.current);
  });

  it("renders role=alert error message inside dialog when deletion fails", () => {
    render(
      <DeleteMessageDialog
        open
        isPending={false}
        errorMessage="The 15-minute window to edit or delete this message has passed."
        onCancel={vi.fn()}
        onConfirm={vi.fn()}
      />,
    );

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain(
      "The 15-minute window to edit or delete this message has passed.",
    );
  });
});

describe("MessageBubble deleted anatomy (US-32)", () => {
  it("renders neutral deleted placeholder, preserves timestamp, hides Edited label, and omits action menu", () => {
    render(
      <MessageBubble
        item={makeMessage({
          body: "This message was deleted",
          isDeleted: true,
          editedAt: "2026-12-28T14:05:00Z",
          deletedAt: "2026-12-28T14:10:00Z",
        })}
        isOwn
        showSenderName={false}
        canModifyMessages
        onStartEdit={vi.fn()}
        onRequestDelete={vi.fn()}
      />,
    );

    const placeholder = screen.getByText("This message was deleted");
    expect(placeholder).toBeTruthy();
    expect(placeholder.className).toContain("italic");
    expect(screen.queryByText("Edited")).toBeNull();
    expect(screen.queryByRole("button", { name: "Message actions" })).toBeNull();
    expect(screen.getByRole("button", { name: /Message details, sent/i })).toBeTruthy();
  });
});

describe("MessageActionMenu and InlineMessageEditor keyboard and error branches", () => {
  it("wraps ArrowDown/ArrowUp focus across menu items and closes on outside click", () => {
    const onOpenChange = vi.fn();
    render(
      <div>
        <button type="button">Outside</button>
        <MessageActionMenu
          isOwn
          isDeleted={false}
          canModifyMessages
          createdAt={new Date().toISOString()}
          onReply={vi.fn()}
          onEdit={vi.fn()}
          onDelete={vi.fn()}
          onOpenChange={onOpenChange}
        />
      </div>,
    );

    const trigger = screen.getByRole("button", { name: "Message actions" });
    fireEvent.click(trigger);
    expect(onOpenChange).toHaveBeenCalledWith(true);

    const replyItem = screen.getByRole("menuitem", { name: "Reply" });
    const editItem = screen.getByRole("menuitem", { name: "Edit" });
    const deleteItem = screen.getByRole("menuitem", { name: "Delete" });
    const menu = screen.getByRole("menu", { name: "Message actions" });

    expect(document.activeElement).toBe(replyItem);
    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(document.activeElement).toBe(editItem);
    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(document.activeElement).toBe(deleteItem);
    fireEvent.keyDown(menu, { key: "ArrowDown" });
    expect(document.activeElement).toBe(replyItem);
    fireEvent.keyDown(menu, { key: "ArrowUp" });
    expect(document.activeElement).toBe(deleteItem);

    fireEvent.mouseDown(screen.getByRole("button", { name: "Outside" }));
    expect(screen.queryByRole("menu")).toBeNull();
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("handles Shift+Enter, paste truncation, 429 rate-limit error, and generic error in InlineMessageEditor", async () => {
    const onSave = vi
      .fn()
      .mockRejectedValueOnce(new ApiError({ status: 429, code: "rate_limited", message: "Too fast" }))
      .mockRejectedValueOnce(new Error("boom"));

    render(
      <InlineMessageEditor initialBody="Hello" onSave={onSave} onCancel={vi.fn()} />,
    );

    const textarea = screen.getByLabelText("Edit message") as HTMLTextAreaElement;
    // Shift+Enter does not submit
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });
    expect(onSave).not.toHaveBeenCalled();

    // Paste overflowing text gets truncated cleanly
    fireEvent.paste(textarea, {
      clipboardData: {
        files: [],
        items: [],
        getData: (type: string) => (type === "text/plain" ? "z".repeat(2010) : ""),
      },
    });
    expect(textarea.value.length).toBe(2000);
    expect(screen.getByText("2,000 / 2,000")).toBeTruthy();

    // Submit 429 -> shows neutral rate-limit message
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain(
        "Too many attempts. Please wait a moment and try again.",
      ),
    );

    // Submit generic failure -> shows generic message
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain(
        "Your edit could not be saved. Please try again.",
      ),
    );
  });

  it("toggles timestamp details popover and closes it on Escape", () => {
    render(
      <MessageBubble
        item={makeMessage({ body: "Check details" })}
        isOwn
        showSenderName={false}
      />,
    );

    const detailsBtn = screen.getByRole("button", { name: /Message details, sent/i });
    fireEvent.click(detailsBtn);
    expect(detailsBtn.getAttribute("aria-expanded")).toBe("true");

    fireEvent.keyDown(window, { key: "Escape" });
    expect(detailsBtn.getAttribute("aria-expanded")).toBe("false");
  });

  it("shows tooltip on timestamp hover/focus, closes popover on outside click, and invokes Bubble action callbacks", () => {
    const onReply = vi.fn();
    const onStartEdit = vi.fn();
    const onRequestDelete = vi.fn();

    render(
      <div>
        <button type="button">Outside bubble</button>
        <MessageBubble
          item={makeMessage({ body: "Interactive bubble" })}
          isOwn
          showSenderName={false}
          canModifyMessages
          onReply={onReply}
          onStartEdit={onStartEdit}
          onRequestDelete={onRequestDelete}
        />
      </div>,
    );

    const detailsBtn = screen.getByRole("button", { name: /Message details, sent/i });
    fireEvent.mouseEnter(detailsBtn);
    expect(screen.getByRole("tooltip")).toBeTruthy();
    fireEvent.mouseLeave(detailsBtn);
    expect(screen.queryByRole("tooltip")).toBeNull();

    fireEvent.focus(detailsBtn);
    expect(screen.getByRole("tooltip")).toBeTruthy();
    fireEvent.keyDown(detailsBtn, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).toBeNull();

    fireEvent.focus(detailsBtn);
    fireEvent.blur(detailsBtn);
    expect(screen.queryByRole("tooltip")).toBeNull();

    fireEvent.click(detailsBtn);
    expect(detailsBtn.getAttribute("aria-expanded")).toBe("true");
    fireEvent.mouseDown(screen.getByRole("button", { name: "Outside bubble" }));
    expect(detailsBtn.getAttribute("aria-expanded")).toBe("false");

    const trigger = screen.getByRole("button", { name: "Message actions" });
    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("menuitem", { name: "Reply" }));
    expect(onReply).toHaveBeenCalledTimes(1);

    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("menuitem", { name: "Edit" }));
    expect(onStartEdit).toHaveBeenCalledWith("msg-1");

    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("menuitem", { name: "Delete" }));
    expect(onRequestDelete).toHaveBeenCalledTimes(1);
  });

  it("handles IME composition truncation and media paste rejection in InlineMessageEditor", () => {
    const onMediaRejected = vi.fn();
    render(
      <InlineMessageEditor
        initialBody="Start"
        onSave={vi.fn()}
        onCancel={vi.fn()}
        onMediaRejected={onMediaRejected}
      />,
    );

    const textarea = screen.getByLabelText("Edit message") as HTMLTextAreaElement;

    fireEvent.paste(textarea, {
      clipboardData: {
        files: [new File(["img"], "pic.png", { type: "image/png" })],
        items: [],
        getData: () => "",
      },
    });
    expect(onMediaRejected).toHaveBeenCalledTimes(1);

    fireEvent.compositionStart(textarea);
    fireEvent.change(textarea, { target: { value: "k".repeat(2005) } });
    fireEvent.compositionEnd(textarea, { target: { value: "k".repeat(2005) } });
    expect(textarea.value.length).toBe(2000);
  });

  it("shows and dismisses media rejection notice on drop and paste in ConversationPanel", () => {
    render(
      <ConversationPanel
        conversation={{
          id: "c1",
          type: "dm",
          title: "Bob",
          partnerId: "u2",
          partnerUsername: "bob",
          effectiveActivityAt: "2026-12-28T12:00:00Z",
          lastMessagePreview: null,
          lastMessageSenderId: null,
          unreadCount: 0,
          firstUnreadSeq: null,
          lastReadSeq: null,
        }}
      />,
    );

    const panel = screen.getByRole("main", { name: "Active conversation" });
    const file = new File(["bytes"], "photo.png", { type: "image/png" });
    const dataTransfer = {
      types: ["Files"],
      files: [file],
      items: [{ kind: "file" }],
    };

    fireEvent.dragEnter(panel, { dataTransfer });
    fireEvent.dragOver(panel, { dataTransfer });
    fireEvent.drop(panel, { dataTransfer });
    expect(screen.getByText("Only text messages are supported.")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Dismiss notice" }));
    expect(screen.queryByText("Only text messages are supported.")).toBeNull();

    fireEvent.paste(panel, { clipboardData: dataTransfer });
    expect(screen.getByText("Only text messages are supported.")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Dismiss notice" }));
    fireEvent.drop(panel, {
      dataTransfer: { types: [], files: [], items: [{ kind: "file" }] },
    });
    expect(screen.getByText("Only text messages are supported.")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Dismiss notice" }));
    fireEvent.drop(panel, {
      dataTransfer: { types: ["text/plain"], files: [], items: [{ kind: "string" }] },
    });
    expect(screen.queryByText("Only text messages are supported.")).toBeNull();
  });

  it("handles over-limit change, IME normal completion, and blank Enter in InlineMessageEditor", () => {
    const onSave = vi.fn();
    render(<InlineMessageEditor initialBody="Hi" onSave={onSave} onCancel={vi.fn()} />);
    const textarea = screen.getByLabelText("Edit message") as HTMLTextAreaElement;

    fireEvent.change(textarea, { target: { value: "m".repeat(2005) } });
    expect(textarea.value.length).toBe(2000);

    fireEvent.compositionStart(textarea);
    fireEvent.compositionEnd(textarea, { target: { value: "short" } });
    expect(textarea.value).toBe("short");

    fireEvent.change(textarea, { target: { value: "   " } });
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onSave).not.toHaveBeenCalled();

    fireEvent.change(textarea, { target: { value: "Updated via Enter" } });
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onSave).toHaveBeenCalledWith("Updated via Enter");
  });
});

function mockFineHoverPointer(matches: boolean) {
  const listeners = new Set<(event: MediaQueryListEvent) => void>();
  const mql = {
    matches,
    media: "(hover: hover) and (pointer: fine)",
    onchange: null,
    addEventListener: vi.fn((_event: string, listener: (e: MediaQueryListEvent) => void) => {
      listeners.add(listener);
    }),
    removeEventListener: vi.fn((_event: string, listener: (e: MediaQueryListEvent) => void) => {
      listeners.delete(listener);
    }),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  } as unknown as MediaQueryList;

  const originalMatchMedia = window.matchMedia;
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: vi.fn().mockReturnValue(mql),
  });

  return {
    restore() {
      Object.defineProperty(window, "matchMedia", {
        configurable: true,
        writable: true,
        value: originalMatchMedia,
      });
    },
    setMatches(next: boolean) {
      (mql as { matches: boolean }).matches = next;
      for (const listener of listeners) {
        listener({ matches: next, media: mql.media } as MediaQueryListEvent);
      }
    },
  };
}

describe("MessageBubble adaptive trigger: desktop hover vs touch long-press", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("desktop fine-hover pointer hides three-dots with opacity-0 until hover/focus/open", () => {
    const media = mockFineHoverPointer(true);
    try {
      render(
        <MessageBubble
          item={makeMessage({ body: "Desktop message" })}
          isOwn
          showSenderName={false}
          canModifyMessages
          onReply={vi.fn()}
          onStartEdit={vi.fn()}
          onRequestDelete={vi.fn()}
        />,
      );

      const row = screen.getByTestId("message-bubble-msg-1");
      expect(row.className).toContain("group/message");

      const trigger = screen.getByRole("button", { name: "Message actions" });
      expect(trigger.className).toContain("opacity-0");
      expect(trigger.className).toContain("group-hover/message:opacity-100");
      expect(trigger.className).toContain("group-focus-within/message:opacity-100");

      // Opening menu keeps trigger visible with opacity-100
      fireEvent.click(trigger);
      expect(trigger.className).toContain("opacity-100");
      expect(trigger.className).not.toContain("opacity-0");
    } finally {
      media.restore();
    }
  });

  it("touch-only device omits three-dots button and opens menu on 500ms long-press", () => {
    vi.useFakeTimers();
    const media = mockFineHoverPointer(false);
    const onStartEdit = vi.fn();
    const onOpenChange = vi.fn();

    try {
      render(
        <div>
          <button type="button">Outside area</button>
          <MessageBubble
            item={makeMessage({ body: "Touch message https://example.com" })}
            isOwn
            showSenderName={false}
            canModifyMessages
            onReply={vi.fn()}
            onStartEdit={onStartEdit}
            onRequestDelete={vi.fn()}
            onActionMenuOpenChange={onOpenChange}
          />
        </div>,
      );

      // No three-dots button on touch-only devices
      expect(screen.queryByRole("button", { name: "Message actions" })).toBeNull();

      const bodyParagraph = screen.getByText(/Touch message/);

      // Short tap (< 500ms) does not open menu
      fireEvent.touchStart(bodyParagraph, { touches: [{ clientX: 40, clientY: 40 }] });
      act(() => {
        vi.advanceTimersByTime(300);
      });
      fireEvent.touchEnd(bodyParagraph);
      act(() => {
        vi.advanceTimersByTime(300);
      });
      expect(screen.queryByRole("menu", { name: "Message actions" })).toBeNull();

      // Moving > 10px (scroll) cancels long-press
      fireEvent.touchStart(bodyParagraph, { touches: [{ clientX: 40, clientY: 40 }] });
      fireEvent.touchMove(bodyParagraph, { touches: [{ clientX: 40, clientY: 60 }] });
      act(() => {
        vi.advanceTimersByTime(600);
      });
      expect(screen.queryByRole("menu", { name: "Message actions" })).toBeNull();

      // Long-press on internal link or timestamp button is ignored
      const link = screen.getByRole("link", { name: "https://example.com" });
      fireEvent.touchStart(link, { touches: [{ clientX: 40, clientY: 40 }] });
      act(() => {
        vi.advanceTimersByTime(600);
      });
      expect(screen.queryByRole("menu", { name: "Message actions" })).toBeNull();

      // Valid 500ms long-press opens menu and suppresses native contextmenu
      fireEvent.touchStart(bodyParagraph, { touches: [{ clientX: 40, clientY: 40 }] });
      act(() => {
        vi.advanceTimersByTime(500);
      });

      const menu = screen.getByRole("menu", { name: "Message actions" });
      expect(menu).toBeTruthy();
      expect(onOpenChange).toHaveBeenCalledWith(true);

      const contextMenuEvent = new MouseEvent("contextmenu", { bubbles: true, cancelable: true });
      bodyParagraph.dispatchEvent(contextMenuEvent);
      expect(contextMenuEvent.defaultPrevented).toBe(true);

      // Clicking Edit immediately after long-press works (not swallowed by click suppression)
      fireEvent.click(screen.getByRole("menuitem", { name: "Edit" }));
      expect(onStartEdit).toHaveBeenCalledWith("msg-1");
      expect(screen.queryByRole("menu", { name: "Message actions" })).toBeNull();

      // Re-open via long-press and close via outside touchstart
      fireEvent.touchStart(bodyParagraph, { touches: [{ clientX: 40, clientY: 40 }] });
      act(() => {
        vi.advanceTimersByTime(500);
      });
      expect(screen.getByRole("menu", { name: "Message actions" })).toBeTruthy();

      fireEvent.touchStart(screen.getByRole("button", { name: "Outside area" }));
      expect(screen.queryByRole("menu", { name: "Message actions" })).toBeNull();
    } finally {
      media.restore();
    }
  });
});
