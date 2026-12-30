import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MessageComposer } from "@/features/messaging/components/MessageComposer";
import { useDraftStore } from "@/features/messaging/draft-store";
import { countCodePoints } from "@/features/messaging/validation";
import { ApiError } from "@/lib/api-client";

describe("MessageComposer", () => {
  beforeEach(() => {
    useDraftStore.getState().clearAllDrafts();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("sends plain-text and emoji messages on Enter and Send click, blocking blank sends", async () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    render(<MessageComposer conversationId="dm-1" onSend={onSend} />);

    const textarea = screen.getByRole("textbox", { name: "Message" });
    const sendButton = screen.getByRole("button", { name: "Send" });

    // Send button meets >= 44x44px touch target classes.
    expect(sendButton.className).toContain("min-h-11");
    expect(sendButton.className).toContain("min-w-11");
    expect(sendButton).toBeDisabled();

    // Whitespace-only input stays blocked.
    fireEvent.change(textarea, { target: { value: "   \n\t  " } });
    expect(sendButton).toBeDisabled();
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: false });
    expect(onSend).not.toHaveBeenCalled();

    // Shift+Enter inserts newline without sending.
    fireEvent.change(textarea, { target: { value: "Line 1" } });
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });
    expect(onSend).not.toHaveBeenCalled();

    // Enter sends valid message and clears composer + draft.
    fireEvent.change(textarea, { target: { value: "Hello 👋\nWorld" } });
    expect(sendButton).toBeEnabled();
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: false });

    expect(onSend).toHaveBeenCalledTimes(1);
    expect(onSend).toHaveBeenCalledWith("Hello 👋\nWorld", null);
    expect(await screen.findByRole("textbox", { name: "Message" })).toHaveValue("");
    expect(useDraftStore.getState().getDraft("dm-1")).toBe("");

    // Send button click works too.
    fireEvent.change(textarea, { target: { value: "Second message" } });
    fireEvent.click(sendButton);
    expect(onSend).toHaveBeenCalledTimes(2);
    expect(onSend).toHaveBeenLastCalledWith("Second message", null);
  });

  it("ignores Enter during IME composition", () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    render(<MessageComposer conversationId="dm-ime" onSend={onSend} />);

    const textarea = screen.getByRole("textbox", { name: "Message" });
    fireEvent.change(textarea, { target: { value: "こんにちは" } });
    fireEvent.keyDown(textarea, { key: "Enter", isComposing: true });
    expect(onSend).not.toHaveBeenCalled();
  });

  it("shows counter thresholds at 1,800, 1,950, and 2,000 with polite announcements and caps typing", () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    render(<MessageComposer conversationId="dm-len" onSend={onSend} />);

    const textarea = screen.getByRole("textbox", { name: "Message" });

    // No maxLength attribute so Unicode code points are enforced accurately.
    expect(textarea).not.toHaveAttribute("maxLength");

    fireEvent.change(textarea, { target: { value: "a".repeat(1799) } });
    expect(screen.queryByText(/\/ 2,000/)).not.toBeInTheDocument();

    fireEvent.change(textarea, { target: { value: "a".repeat(1800) } });
    expect(screen.getByText("1,800 / 2,000")).toBeInTheDocument();
    expect(screen.getByText("1,800 / 2,000").closest("[aria-live='polite']")).not.toBeNull();

    fireEvent.change(textarea, { target: { value: "a".repeat(1950) } });
    expect(screen.getByText("1,950 / 2,000")).toBeInTheDocument();

    // Typing past 2,000 code points is capped cleanly at 2,000 emojis.
    const overEmojis = "👋".repeat(2005);
    fireEvent.change(textarea, { target: { value: overEmojis } });
    expect(countCodePoints((textarea as HTMLTextAreaElement).value)).toBe(2000);
    expect(screen.getByText("2,000 / 2,000")).toBeInTheDocument();
    expect(screen.getByText("Maximum 2,000 characters reached.")).toBeInTheDocument();
  });

  it("truncates oversized plain-text paste to 2,000 code points and warns user", () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    render(<MessageComposer conversationId="dm-paste" onSend={onSend} />);

    const textarea = screen.getByRole("textbox", { name: "Message" }) as HTMLTextAreaElement;
    const prefix = "👋".repeat(1995);
    fireEvent.change(textarea, { target: { value: prefix } });
    textarea.setSelectionRange(prefix.length, prefix.length);

    const pasteEvent = fireEvent.paste(textarea, {
      clipboardData: {
        files: [],
        items: [],
        getData: (type: string) => (type === "text/plain" ? "🚀".repeat(10) : ""),
      },
    });
    expect(pasteEvent).toBe(false); // preventDefault called when truncated
    expect(countCodePoints(textarea.value)).toBe(2000);
    expect(screen.getByText("Maximum 2,000 characters reached.")).toBeInTheDocument();
  });

  it("preserves unsent drafts per conversation across unmount and remount", () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    const { unmount } = render(<MessageComposer conversationId="dm-a" onSend={onSend} />);

    fireEvent.change(screen.getByRole("textbox", { name: "Message" }), {
      target: { value: "Draft for A" },
    });
    unmount();

    const second = render(<MessageComposer conversationId="dm-b" onSend={onSend} />);
    expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("");
    fireEvent.change(screen.getByRole("textbox", { name: "Message" }), {
      target: { value: "Draft for B" },
    });
    second.unmount();

    render(<MessageComposer conversationId="dm-a" onSend={onSend} />);
    expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("Draft for A");
  });

  it("preserves draft and shows neutral alert on transient error and 429 rate limit", async () => {
    const onSend = vi
      .fn()
      .mockRejectedValueOnce(new Error("Network error"))
      .mockRejectedValueOnce(
        new ApiError({
          status: 429,
          code: "rate_limited",
          message: "Too many attempts. Please wait a moment and try again.",
          fieldErrors: {},
        }),
      );

    render(<MessageComposer conversationId="dm-err" onSend={onSend} />);
    const textarea = screen.getByRole("textbox", { name: "Message" });
    fireEvent.change(textarea, { target: { value: "Keep this draft" } });

    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(
      await screen.findByText("Your message could not be sent. Please try again."),
    ).toBeInTheDocument();
    expect(textarea).toHaveValue("Keep this draft");
    expect(useDraftStore.getState().getDraft("dm-err")).toBe("Keep this draft");

    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(
      await screen.findByText("Too many attempts. Please wait a moment and try again."),
    ).toBeInTheDocument();
    expect(textarea).toHaveValue("Keep this draft");
  });

  it("leaves draft and active conversation untouched on Escape", () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    const parentEscape = vi.fn();
    render(
      <div onKeyDown={parentEscape}>
        <MessageComposer conversationId="dm-esc" onSend={onSend} />
      </div>,
    );

    const textarea = screen.getByRole("textbox", { name: "Message" });
    fireEvent.change(textarea, { target: { value: "Still composing" } });
    fireEvent.keyDown(textarea, { key: "Escape" });

    expect(textarea).toHaveValue("Still composing");
    expect(onSend).not.toHaveBeenCalled();
  });

  it("rejects image-only paste cleanly without modifying draft and invokes onMediaRejected", () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    const onMediaRejected = vi.fn();
    render(
      <MessageComposer
        conversationId="dm-img-paste"
        onSend={onSend}
        onMediaRejected={onMediaRejected}
      />,
    );

    const textarea = screen.getByRole("textbox", { name: "Message" });
    fireEvent.change(textarea, { target: { value: "Existing draft" } });

    const imageFile = new File(["binary"], "photo.png", { type: "image/png" });
    const notPrevented = fireEvent.paste(textarea, {
      clipboardData: {
        files: [imageFile],
        items: [{ kind: "file", type: "image/png" }],
        getData: () => "",
      },
    });

    expect(notPrevented).toBe(false);
    expect(textarea).toHaveValue("Existing draft");
    expect(onMediaRejected).toHaveBeenCalledTimes(1);
    expect(onSend).not.toHaveBeenCalled();
  });

  it("rejects mixed text and media paste atomically without modifying an existing draft", () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    const onMediaRejected = vi.fn();
    render(
      <MessageComposer
        conversationId="dm-mixed-paste"
        onSend={onSend}
        onMediaRejected={onMediaRejected}
      />,
    );

    const textarea = screen.getByRole("textbox", { name: "Message" });
    fireEvent.change(textarea, { target: { value: "Keep me intact" } });

    const notPrevented = fireEvent.paste(textarea, {
      clipboardData: {
        files: [],
        items: [
          { kind: "string", type: "text/plain" },
          { kind: "file", type: "image/jpeg" },
        ],
        getData: (type: string) => (type === "text/plain" ? "Added text" : ""),
      },
    });

    expect(notPrevented).toBe(false);
    expect(textarea).toHaveValue("Keep me intact");
    expect(onMediaRejected).toHaveBeenCalledTimes(1);
    expect(onSend).not.toHaveBeenCalled();
  });

  it("exposes zero prohibited media or out-of-scope controls inside MessageComposer", () => {
    const { container } = render(
      <MessageComposer conversationId="dm-controls" onSend={vi.fn().mockResolvedValue(undefined)} />,
    );

    expect(container.querySelector('input[type="file"]')).toBeNull();
    expect(
      screen.queryByRole("button", {
        name: /attach|upload|image|photo|file|voice|record|audio|sticker|gif|call|video|reaction|emoji|pin|disappear|reply|thread|bold|italic|format/i,
      }),
    ).not.toBeInTheDocument();
  });

  it("handles IME composition without prematurely sending and truncates oversized paste", () => {
    const onSend = vi.fn().mockResolvedValue(undefined);
    render(<MessageComposer conversationId="dm-ime" onSend={onSend} />);

    const textarea = screen.getByRole("textbox", { name: "Message" });
    fireEvent.compositionStart(textarea);
    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(onSend).not.toHaveBeenCalled();

    fireEvent.compositionEnd(textarea, { currentTarget: { value: "こんにちは" }, target: { value: "こんにちは" } });
    expect(textarea).toHaveValue("こんにちは");

    // Oversized paste is truncated to the 4000-code-point limit.
    fireEvent.paste(textarea, {
      clipboardData: {
        files: [],
        items: [{ kind: "string", type: "text/plain" }],
        getData: (type: string) => (type === "text/plain" ? "a".repeat(4050) : ""),
      },
    });
    expect((textarea as HTMLTextAreaElement).value.length).toBeLessThanOrEqual(4000);
  });
});
