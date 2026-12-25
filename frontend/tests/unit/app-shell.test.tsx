import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "@/features/shell/AppShell";
import {
  ConversationDataProvider,
  type ConversationSummary,
} from "@/features/shell/conversation-data";
import { ShellSidebar } from "@/features/shell/components/ShellSidebar";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";
import { useAuthStore } from "@/lib/auth-store";

const BASE_USER: UserProfile = {
  id: "550e8400-e29b-41d4-a716-446655440000",
  display_name: "Alex  Rivera",
  username: "Alex_Rivera",
  email: "Alex@Example.com",
  created_at: "2026-12-23T12:00:00Z",
  updated_at: "2026-12-23T12:00:00Z",
};

const BASE_SESSION: AuthSessionResponse = {
  access_token: "access-jwt-shell",
  refresh_token: "refresh-token-shell",
  token_type: "bearer",
  expires_in: 900,
  user: BASE_USER,
};

const SAMPLE_CONVERSATIONS: readonly ConversationSummary[] = [
  { id: "conv-1", title: "Maya Chen" },
  { id: "conv-2", title: "Weekend Hiking Group With A Very Long Descriptive Title That Should Truncate" },
];

function setViewportWidth(width: number) {
  Object.defineProperty(window, "innerWidth", {
    configurable: true,
    writable: true,
    value: width,
  });
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query === "(min-width: 768px)" ? width >= 768 : false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(() => true),
  }));
}

function renderShell(options?: {
  initialEntry?: string;
  conversations?: readonly ConversationSummary[];
  user?: UserProfile;
  width?: number;
  onSignOut?: () => void;
  isSigningOut?: boolean;
}) {
  const {
    initialEntry = "/",
    conversations = SAMPLE_CONVERSATIONS,
    user = BASE_USER,
    width = 1280,
    onSignOut,
    isSigningOut = false,
  } = options ?? {};

  setViewportWidth(width);
  useAuthStore.getState().setSession({ ...BASE_SESSION, user });

  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <ConversationDataProvider value={conversations}>
        <MemoryRouter initialEntries={[initialEntry]}>
          <Routes>
            <Route
              element={<AppShell onSignOut={onSignOut} isSigningOut={isSigningOut} />}
            >
              <Route path="/" element={null} />
              <Route path="/conversations/:conversationId" element={null} />
            </Route>
          </Routes>
        </MemoryRouter>
      </ConversationDataProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  useAuthStore.getState().reset();
  setViewportWidth(1280);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("AppShell desktop split layout (T007)", () => {
  it("renders sidebar aside and active conversation main simultaneously without Back button on desktop", () => {
    renderShell({ initialEntry: "/conversations/conv-1" });

    const sidebar = screen.getByRole("complementary", { name: "Conversations" });
    const main = screen.getByRole("main", { name: "Active conversation" });

    expect(sidebar).toBeInTheDocument();
    expect(main).toBeInTheDocument();
    expect(screen.getAllByRole("main")).toHaveLength(1);

    const activeHeading = within(main).getByRole("heading", { level: 1, name: "Maya Chen" });
    expect(activeHeading).toBeInTheDocument();
    expect(activeHeading).toHaveAttribute("tabindex", "-1");
    expect(activeHeading).toHaveClass("truncate");

    expect(within(main).queryByRole("button", { name: "Back" })).not.toBeInTheDocument();

    const conversationNav = within(sidebar).getByRole("navigation", {
      name: "Conversation list",
    });
    const activeRow = within(conversationNav).getByRole("button", { name: "Maya Chen" });
    const inactiveRow = within(conversationNav).getByRole("button", {
      name: SAMPLE_CONVERSATIONS[1]!.title,
    });

    expect(activeRow).toHaveAttribute("aria-current", "page");
    expect(activeRow).toHaveClass("min-h-11");
    expect(inactiveRow).not.toHaveAttribute("aria-current");
    expect(inactiveRow).toHaveClass("min-h-11");
  });

  it("renders authoritative display_name preserving internal spaces, immutable @username casing, and account controls", () => {
    renderShell({ initialEntry: "/conversations/conv-1" });

    const sidebar = screen.getByRole("complementary", { name: "Conversations" });
    const header = within(sidebar).getByRole("banner");

    const firstParagraph = header.querySelector("p");
    expect(firstParagraph).not.toBeNull();
    expect(firstParagraph?.textContent).toBe("Alex  Rivera");
    expect(firstParagraph).toHaveClass("truncate", "whitespace-pre");

    const usernameParagraph = within(header).getByText("@Alex_Rivera");
    expect(usernameParagraph).toHaveClass("truncate");

    const actionsNav = within(header).getByRole("navigation", { name: "Account actions" });
    expect(actionsNav).toHaveClass("flex-wrap");

    const settingsLink = within(actionsNav).getByRole("link", { name: "Account settings" });
    expect(settingsLink).toHaveAttribute("href", "/settings");
    expect(settingsLink).toHaveClass("min-h-11", "shrink-0");

    const signOutButton = within(actionsNav).getByRole("button", { name: "Sign out" });
    expect(signOutButton).toHaveClass("min-h-11", "shrink-0");
  });

  it("shows disabled Signing out... state in the sidebar header when sign-out is pending", () => {
    renderShell({ initialEntry: "/conversations/conv-1", isSigningOut: true });

    const signOutButton = screen.getByRole("button", { name: "Signing out..." });
    expect(signOutButton).toBeDisabled();
  });

  it("truncates 50-code-point unspaced display names including emojis cleanly inside min-w-0 flex containers", () => {
    const longEmojiName = `🚀${"A".repeat(48)}🎉`;
    renderShell({
      initialEntry: "/conversations/conv-1",
      user: { ...BASE_USER, display_name: longEmojiName },
    });

    const sidebar = screen.getByRole("complementary", { name: "Conversations" });
    const header = within(sidebar).getByRole("banner");
    const nameEl = header.querySelector("p");
    expect(nameEl?.textContent).toBe(longEmojiName);
    expect(nameEl).toHaveClass("truncate", "whitespace-pre");
    expect(nameEl?.parentElement).toHaveClass("min-w-0");
  });

  it("renders minimal 'No conversations yet' as h2 on desktop and h1 on mobile via ShellSidebar", () => {
    const { rerender } = render(
      <MemoryRouter>
        <ShellSidebar
          user={BASE_USER}
          conversations={[]}
          activeConversationId={null}
          viewportMode="desktop"
          isSigningOut={false}
          onSelectConversation={vi.fn()}
          onSignOut={vi.fn()}
        />
      </MemoryRouter>,
    );

    expect(
      screen.getByRole("heading", { level: 2, name: "No conversations yet" }),
    ).toBeInTheDocument();

    rerender(
      <MemoryRouter>
        <ShellSidebar
          user={BASE_USER}
          conversations={[]}
          activeConversationId={null}
          viewportMode="mobile"
          isSigningOut={false}
          onSelectConversation={vi.fn()}
          onSignOut={vi.fn()}
        />
      </MemoryRouter>,
    );

    expect(
      screen.getByRole("heading", { level: 1, name: "No conversations yet" }),
    ).toBeInTheDocument();
  });

  it("renders desktop split view with zero conversations and zero fake or prohibited controls", () => {
    renderShell({ initialEntry: "/", conversations: [] });

    const sidebar = screen.getByRole("complementary", { name: "Conversations" });
    const main = screen.getByRole("main");

    expect(
      within(sidebar).getByRole("heading", { level: 2, name: "No conversations yet" }),
    ).toBeInTheDocument();
    expect(main).toBeInTheDocument();
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);

    // Zero fake/prohibited controls (INV-5)
    expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /all/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /direct messages/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /groups/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /unread/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /new group/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /send/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /manage display name/i })).not.toBeInTheDocument();
  });
});
