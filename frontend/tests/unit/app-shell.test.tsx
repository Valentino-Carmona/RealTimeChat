import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useNavigationType,
  type NavigateFunction,
} from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthBootstrap } from "@/app/App";
import { AppRouter } from "@/app/router";
import { CURRENT_USER_QUERY_KEY } from "@/features/accounts/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import { HomePage, type HomePageProps } from "@/features/accounts/pages/HomePage";
import { AppShell } from "@/features/shell/AppShell";
import {
  ConversationDataProvider,
  type ConversationSummary,
} from "@/features/shell/conversation-data";
import { ShellSidebar } from "@/features/shell/components/ShellSidebar";
import type { AuthSessionResponse, UserProfile } from "@/features/accounts/types";
import { AUTH_BROADCAST_CHANNEL_NAME, useAuthStore } from "@/lib/auth-store";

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

interface RouterSnapshot {
  pathname: string;
  key: string;
  state: unknown;
  navigationType: string;
}

function RouterProbe({
  onUpdate,
  onNavigateRef,
}: {
  onUpdate: (snapshot: RouterSnapshot) => void;
  onNavigateRef?: { current: NavigateFunction | null };
}) {
  const location = useLocation();
  const navigationType = useNavigationType();
  const navigate = useNavigate();

  if (onNavigateRef) {
    onNavigateRef.current = navigate;
  }

  onUpdate({
    pathname: location.pathname,
    key: location.key,
    state: location.state,
    navigationType,
  });

  return null;
}

function renderShell(options?: {
  initialEntry?: string | { pathname: string; state?: unknown };
  conversations?: readonly ConversationSummary[];
  user?: UserProfile;
  width?: number;
  skipViewportSetup?: boolean;
  onSignOut?: () => void;
  isSigningOut?: boolean;
  onRouterUpdate?: (snapshot: RouterSnapshot) => void;
  navigateRef?: { current: NavigateFunction | null };
  extraChildren?: React.ReactNode;
}) {
  const {
    initialEntry = "/",
    conversations = SAMPLE_CONVERSATIONS,
    user = BASE_USER,
    width = 1280,
    skipViewportSetup = false,
    onSignOut,
    isSigningOut = false,
    onRouterUpdate,
    navigateRef,
    extraChildren,
  } = options ?? {};

  if (!skipViewportSetup) {
    setViewportWidth(width);
  }
  useAuthStore.getState().setSession({ ...BASE_SESSION, user });

  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  const makeTree = (nextConversations: readonly ConversationSummary[]) => (
    <QueryClientProvider client={queryClient}>
      <ConversationDataProvider value={nextConversations}>
        <MemoryRouter initialEntries={[initialEntry]}>
          {onRouterUpdate && (
            <RouterProbe onUpdate={onRouterUpdate} onNavigateRef={navigateRef} />
          )}
          {extraChildren}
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
    </QueryClientProvider>
  );

  const view = render(makeTree(conversations));
  return {
    ...view,
    rerenderConversations: (nextConversations: readonly ConversationSummary[]) =>
      view.rerender(makeTree(nextConversations)),
  };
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
    expect(activeRow).toHaveClass("min-h-[56px]");
    expect(inactiveRow).not.toHaveAttribute("aria-current");
    expect(inactiveRow).toHaveClass("min-h-[56px]");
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

    // Directory search is active in 003; zero other fake/prohibited controls remain (INV-5 / FR-028)
    expect(within(sidebar).getByRole("searchbox", { name: "Search users" })).toBeInTheDocument();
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

describe("AppShell history stack, Escape handling, and unavailable notice (T011)", () => {
  it("pushes encoded URL with fromList on first select, replaces on switch A->B, and ignores re-select B->B", async () => {
    const user = userEvent.setup();
    const specialConversations: readonly ConversationSummary[] = [
      { id: "conv 1?a=b", title: "Alpha Room" },
      { id: "conv-2", title: "Beta Room" },
    ];
    let latest: RouterSnapshot = { pathname: "/", key: "", state: null, navigationType: "POP" };
    const navigateRef: { current: NavigateFunction | null } = { current: null };

    renderShell({
      initialEntry: "/",
      conversations: specialConversations,
      onRouterUpdate: (snapshot) => {
        latest = snapshot;
      },
      navigateRef,
    });

    await user.click(screen.getByRole("button", { name: "Alpha Room" }));
    expect(latest.pathname).toBe(`/conversations/${encodeURIComponent("conv 1?a=b")}`);
    expect(latest.navigationType).toBe("PUSH");
    expect(latest.state).toEqual({ fromList: true });
    expect(screen.getByRole("heading", { level: 1, name: "Alpha Room" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Beta Room" }));
    expect(latest.pathname).toBe("/conversations/conv-2");
    expect(latest.navigationType).toBe("REPLACE");
    expect(latest.state).toEqual({ fromList: true });
    expect(screen.getByRole("heading", { level: 1, name: "Beta Room" })).toBeInTheDocument();

    const keyBeforeReselect = latest.key;
    await user.click(screen.getByRole("button", { name: "Beta Room" }));
    expect(latest.key).toBe(keyBeforeReselect);
    expect(latest.pathname).toBe("/conversations/conv-2");

    // One browser Back step returns straight to unselected root (no chat-to-chat stack).
    act(() => {
      navigateRef.current?.(-1);
    });
    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(screen.getByRole("heading", { level: 1, name: "Select a conversation" })).toBeInTheDocument();
  });

  it("deselects on Escape outside text inputs and ignores Escape inside inputs, textareas, selects, contentEditable, IME, or unselected state", async () => {
    const user = userEvent.setup();
    let latest: RouterSnapshot = { pathname: "/", key: "", state: null, navigationType: "POP" };

    renderShell({
      initialEntry: "/",
      conversations: SAMPLE_CONVERSATIONS,
      onRouterUpdate: (snapshot) => {
        latest = snapshot;
      },
      extraChildren: (
        <div data-testid="test-inputs">
          <input aria-label="Test input" />
          <textarea aria-label="Test textarea" />
          <select aria-label="Test select">
            <option value="one">One</option>
          </select>
          <div role="textbox" aria-label="Test editable" contentEditable suppressContentEditableWarning />
        </div>
      ),
    });

    // Unselected Escape is a safe no-op.
    fireEvent.keyDown(window, { key: "Escape" });
    expect(latest.pathname).toBe("/");

    await user.click(screen.getByRole("button", { name: "Maya Chen" }));
    expect(latest.pathname).toBe("/conversations/conv-1");

    // Escape inside each text input type must NOT deselect.
    fireEvent.keyDown(screen.getByLabelText("Test input"), { key: "Escape" });
    fireEvent.keyDown(screen.getByLabelText("Test textarea"), { key: "Escape" });
    fireEvent.keyDown(screen.getByLabelText("Test select"), { key: "Escape" });
    fireEvent.keyDown(screen.getByLabelText("Test editable"), { key: "Escape" });
    fireEvent.keyDown(window, { key: "Escape", isComposing: true });
    expect(latest.pathname).toBe("/conversations/conv-1");

    // Escape outside inputs deselects cleanly back to /.
    fireEvent.keyDown(document.body, { key: "Escape" });
    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(screen.getByRole("heading", { level: 1, name: "Select a conversation" })).toBeInTheDocument();
  });

  it("redirects unknown conversation ID to / with dismissible neutral alert, clears router state, and re-shows notice on a second unavailable redirect", async () => {
    const user = userEvent.setup();
    let latest: RouterSnapshot = { pathname: "/", key: "", state: null, navigationType: "POP" };
    const navigateRef: { current: NavigateFunction | null } = { current: null };

    renderShell({
      initialEntry: "/conversations/does-not-exist",
      conversations: SAMPLE_CONVERSATIONS,
      onRouterUpdate: (snapshot) => {
        latest = snapshot;
      },
      navigateRef,
    });

    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(latest.state).toBeNull();

    const alert = screen.getByRole("status");
    expect(alert).toHaveTextContent("That conversation is not available.");
    expect(alert).not.toHaveTextContent("does-not-exist");

    const dismissButton = within(alert).getByRole("button", { name: "Dismiss notice" });
    expect(dismissButton).toHaveClass("min-h-11", "min-w-11");

    await user.click(dismissButton);
    expect(screen.queryByText("That conversation is not available.")).not.toBeInTheDocument();

    // Second unavailable redirect after dismissing must show the notice again.
    act(() => {
      navigateRef.current?.("/conversations/also-missing");
    });
    await waitFor(() => {
      expect(screen.getByText("That conversation is not available.")).toBeInTheDocument();
    });
    expect(latest.pathname).toBe("/");
    expect(latest.state).toBeNull();

    // Selecting a valid conversation clears the notice immediately.
    await user.click(screen.getByRole("button", { name: "Maya Chen" }));
    expect(latest.pathname).toBe("/conversations/conv-1");
    expect(screen.queryByText("That conversation is not available.")).not.toBeInTheDocument();
  });

  it("redirects cleanly with neutral notice when the active conversation is removed dynamically", async () => {
    let latest: RouterSnapshot = { pathname: "/", key: "", state: null, navigationType: "POP" };

    const { rerenderConversations } = renderShell({
      initialEntry: "/conversations/conv-1",
      conversations: SAMPLE_CONVERSATIONS,
      onRouterUpdate: (snapshot) => {
        latest = snapshot;
      },
    });

    expect(screen.getByRole("heading", { level: 1, name: "Maya Chen" })).toBeInTheDocument();

    rerenderConversations([SAMPLE_CONVERSATIONS[1]!]);

    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(screen.getByText("That conversation is not available.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 1, name: "Maya Chen" })).not.toBeInTheDocument();
  });
});

class MockBroadcastChannel {
  static instances: MockBroadcastChannel[] = [];
  readonly name: string;
  onmessage: ((event: MessageEvent) => void) | null = null;
  private listeners = new Set<(event: MessageEvent) => void>();

  constructor(name: string) {
    this.name = name;
    MockBroadcastChannel.instances.push(this);
  }

  postMessage(data: unknown): void {
    for (const instance of MockBroadcastChannel.instances) {
      if (instance !== this && instance.name === this.name) {
        const event = { data } as MessageEvent;
        instance.onmessage?.(event);
        for (const listener of instance.listeners) {
          listener(event);
        }
      }
    }
  }

  addEventListener(type: string, listener: (event: MessageEvent) => void): void {
    if (type === "message") {
      this.listeners.add(listener);
    }
  }

  removeEventListener(type: string, listener: (event: MessageEvent) => void): void {
    if (type === "message") {
      this.listeners.delete(listener);
    }
  }

  close(): void {
    MockBroadcastChannel.instances = MockBroadcastChannel.instances.filter((i) => i !== this);
  }
}

function renderAppRouter(options?: {
  initialEntry?: string;
  conversations?: readonly ConversationSummary[];
  withBootstrap?: boolean;
}) {
  const {
    initialEntry = "/",
    conversations = SAMPLE_CONVERSATIONS,
    withBootstrap = false,
  } = options ?? {};

  setViewportWidth(1280);

  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  if (useAuthStore.getState().status === "authenticated") {
    queryClient.setQueryData(CURRENT_USER_QUERY_KEY, useAuthStore.getState().user);
  }

  let latest: RouterSnapshot = { pathname: initialEntry, key: "", state: null, navigationType: "POP" };
  const routerTree = (
    <ConversationDataProvider value={conversations}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <RouterProbe
          onUpdate={(snapshot) => {
            latest = snapshot;
          }}
        />
        <AppRouter />
      </MemoryRouter>
    </ConversationDataProvider>
  );

  const view = render(
    <QueryClientProvider client={queryClient}>
      {withBootstrap ? <AuthBootstrap>{routerTree}</AuthBootstrap> : routerTree}
    </QueryClientProvider>,
  );

  return {
    ...view,
    queryClient,
    getLatest: () => latest,
  };
}

describe("AppRouter integration, guards, SettingsPage round trip, and HomePage wrapper (T013)", () => {
  beforeEach(() => {
    MockBroadcastChannel.instances = [];
    vi.stubGlobal("BroadcastChannel", MockBroadcastChannel);
  });

  it("redirects unauthenticated access to / and /conversations/conv-1 to /login with zero shell data", () => {
    useAuthStore.getState().setStatus("unauthenticated");

    const { unmount } = renderAppRouter({ initialEntry: "/" });
    expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
    expect(screen.queryByText("Maya Chen")).not.toBeInTheDocument();
    unmount();

    renderAppRouter({ initialEntry: "/conversations/conv-1" });
    expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
    expect(screen.queryByText("Maya Chen")).not.toBeInTheDocument();
  });

  it("renders only Checking your session... while auth status is loading", () => {
    useAuthStore.getState().reset();
    renderAppRouter({ initialEntry: "/conversations/conv-1" });

    expect(screen.getByRole("status")).toHaveTextContent("Checking your session...");
    expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
    expect(screen.queryByText("Maya Chen")).not.toBeInTheDocument();
    expect(screen.queryByText("Alex  Rivera")).not.toBeInTheDocument();
  });

  it("redirects /conversations cleanly to / without showing the unavailable notice", async () => {
    useAuthStore.getState().setSession(BASE_SESSION);
    const { getLatest } = renderAppRouter({ initialEntry: "/conversations" });

    await waitFor(() => {
      expect(getLatest().pathname).toBe("/");
    });
    expect(screen.getByRole("complementary", { name: "Conversations" })).toBeInTheDocument();
    expect(screen.queryByText("That conversation is not available.")).not.toBeInTheDocument();
  });

  it("redirects malformed nested route /conversations/a/b to / with dismissible unavailable notice", async () => {
    useAuthStore.getState().setSession(BASE_SESSION);
    const { getLatest } = renderAppRouter({ initialEntry: "/conversations/a/b" });

    await waitFor(() => {
      expect(getLatest().pathname).toBe("/");
    });
    expect(screen.getByRole("status")).toHaveTextContent("That conversation is not available.");
  });

  it("clears active conversation and redirects to /login on header sign out and sibling-tab BroadcastChannel sign out", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/auth/refresh")) {
        return Promise.resolve(
          new Response(JSON.stringify(BASE_SESSION), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response(null, { status: 204 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    // Header sign out while on /conversations/conv-1
    useAuthStore.getState().setSession(BASE_SESSION);
    const first = renderAppRouter({ initialEntry: "/conversations/conv-1" });
    expect(screen.getByRole("heading", { level: 1, name: "Maya Chen" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    });
    expect(screen.queryByText("Maya Chen")).not.toBeInTheDocument();
    first.unmount();

    // Sibling-tab BroadcastChannel sign out with AuthBootstrap mounted
    useAuthStore.getState().setSession(BASE_SESSION);
    useDraftStore.getState().setDraft("conv-1", "Unsent sibling draft");
    renderAppRouter({ initialEntry: "/conversations/conv-1", withBootstrap: true });
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Maya Chen" })).toBeInTheDocument();
    });

    const peerChannel = new MockBroadcastChannel(AUTH_BROADCAST_CHANNEL_NAME);
    act(() => {
      peerChannel.postMessage({ type: "signed_out" });
    });

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sign in to RealTimeChat" })).toBeInTheDocument();
    });
    expect(screen.queryByText("Maya Chen")).not.toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
    expect(useDraftStore.getState().getDraft("conv-1")).toBe("");
    peerChannel.close();
  });

  it("navigates /conversations/conv-1 -> /settings -> updates display name -> Back to app lands unselected on / with updated name and unchanged @username", async () => {
    const user = userEvent.setup();
    const updatedUser: UserProfile = {
      ...BASE_USER,
      display_name: "Jordan  Lee",
      updated_at: "2026-12-25T15:00:00Z",
    };
    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/messages")) {
        return new Response(
          JSON.stringify({ items: [], has_more: false, next_cursor: null }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        );
      }
      return new Response(JSON.stringify(updatedUser), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    useAuthStore.getState().setSession(BASE_SESSION);
    const { getLatest } = renderAppRouter({ initialEntry: "/conversations/conv-1" });

    expect(screen.getByRole("heading", { level: 1, name: "Maya Chen" })).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Account settings" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Account settings" })).toBeInTheDocument();
    });

    const displayNameInput = screen.getByLabelText("Display name");
    await user.clear(displayNameInput);
    await user.type(displayNameInput, "Jordan  Lee");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent(/saved|updated/i);
    });

    await user.click(screen.getByRole("link", { name: "Back to app" }));
    await waitFor(() => {
      expect(getLatest().pathname).toBe("/");
    });

    const sidebar = screen.getByRole("complementary", { name: "Conversations" });
    const header = within(sidebar).getByRole("banner");
    expect(header.querySelector("p")?.textContent).toBe("Jordan  Lee");
    expect(within(header).getByText("@Alex_Rivera")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Select a conversation" })).toBeInTheDocument();
  });

  it("preserves HomePageProps compatibility by delegating HomePage to AppShell", async () => {
    const user = userEvent.setup();
    const onSignOut = vi.fn();
    const props: HomePageProps = { onSignOut, isSigningOut: false };

    setViewportWidth(1280);
    useAuthStore.getState().setSession(BASE_SESSION);
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    const { rerender } = render(
      <QueryClientProvider client={queryClient}>
        <ConversationDataProvider value={SAMPLE_CONVERSATIONS}>
          <MemoryRouter initialEntries={["/"]}>
            <Routes>
              <Route path="/" element={<HomePage {...props} />} />
            </Routes>
          </MemoryRouter>
        </ConversationDataProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByRole("complementary", { name: "Conversations" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(onSignOut).toHaveBeenCalledTimes(1);

    rerender(
      <QueryClientProvider client={queryClient}>
        <ConversationDataProvider value={SAMPLE_CONVERSATIONS}>
          <MemoryRouter initialEntries={["/"]}>
            <Routes>
              <Route path="/" element={<HomePage onSignOut={onSignOut} isSigningOut />} />
            </Routes>
          </MemoryRouter>
        </ConversationDataProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByRole("button", { name: "Signing out..." })).toBeDisabled();
  });
});

describe("AppShell mobile single-pane view duality (T016)", () => {
  it("mounts strictly the conversation list main on mobile when unselected and hides any active conversation panel", () => {
    renderShell({
      initialEntry: "/",
      conversations: SAMPLE_CONVERSATIONS,
      width: 390,
    });

    const listMain = screen.getByRole("main", { name: "Conversations" });
    expect(listMain).toBeInTheDocument();
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
    expect(screen.queryByRole("main", { name: "Active conversation" })).not.toBeInTheDocument();

    const header = within(listMain).getByRole("banner");
    expect(header.querySelector("p")?.textContent).toBe("Alex  Rivera");
    expect(within(header).getByText("@Alex_Rivera")).toBeInTheDocument();
    expect(within(header).getByRole("link", { name: "Account settings" })).toBeInTheDocument();
    expect(within(header).getByRole("button", { name: "Sign out" })).toBeInTheDocument();

    expect(
      within(listMain).getByRole("heading", { level: 1, name: "Conversations" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(within(listMain).getByRole("button", { name: "Maya Chen" })).toHaveClass("min-h-[56px]");
  });

  it("unmounts the list and mounts strictly the active conversation main with 44x44px Back button before h1 without calling requestFullscreen", async () => {
    const user = userEvent.setup();
    const requestFullscreenSpy = vi.fn(() => Promise.resolve());
    Object.defineProperty(HTMLElement.prototype, "requestFullscreen", {
      configurable: true,
      writable: true,
      value: requestFullscreenSpy,
    });

    try {
      renderShell({
        initialEntry: "/",
        conversations: SAMPLE_CONVERSATIONS,
        width: 390,
      });

      await user.click(screen.getByRole("button", { name: "Maya Chen" }));

      expect(screen.queryByRole("main", { name: "Conversations" })).not.toBeInTheDocument();
      expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
      expect(screen.queryByRole("navigation", { name: "Conversation list" })).not.toBeInTheDocument();

      const activeMain = screen.getByRole("main", { name: "Active conversation" });
      expect(activeMain).toBeInTheDocument();
      expect(screen.getAllByRole("main")).toHaveLength(1);

      const activeHeader = within(activeMain).getByRole("banner");
      const backButton = within(activeHeader).getByRole("button", { name: "Back" });
      const titleHeading = within(activeHeader).getByRole("heading", {
        level: 1,
        name: "Maya Chen",
      });

      expect(backButton).toHaveClass("min-h-11", "min-w-11", "shrink-0");
      expect(titleHeading).toHaveAttribute("tabindex", "-1");
      expect(titleHeading).toHaveClass("min-w-0", "flex-1", "truncate");
      expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);

      const orderRelation = backButton.compareDocumentPosition(titleHeading);
      expect(orderRelation & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

      expect(requestFullscreenSpy).not.toHaveBeenCalled();
    } finally {
      Reflect.deleteProperty(HTMLElement.prototype, "requestFullscreen");
    }
  });

  it("applies responsive overflow-prevention classes on narrow 320px mobile headers for both list and active conversation", () => {
    const longEmojiName = `🚀${"A".repeat(48)}🎉`;
    const { unmount } = renderShell({
      initialEntry: "/",
      conversations: SAMPLE_CONVERSATIONS,
      user: { ...BASE_USER, display_name: longEmojiName },
      width: 320,
    });

    const listMain = screen.getByRole("main", { name: "Conversations" });
    const listHeader = within(listMain).getByRole("banner");
    const nameEl = listHeader.querySelector("p");
    expect(nameEl).toHaveClass("truncate", "whitespace-pre");
    expect(nameEl?.parentElement).toHaveClass("min-w-0");
    expect(within(listHeader).getByText("@Alex_Rivera")).toHaveClass("truncate");

    const actionsNav = within(listHeader).getByRole("navigation", { name: "Account actions" });
    expect(actionsNav).toHaveClass("flex-wrap");
    expect(within(actionsNav).getByRole("link", { name: "Account settings" })).toHaveClass(
      "min-h-11",
      "shrink-0",
    );
    expect(within(actionsNav).getByRole("button", { name: "Sign out" })).toHaveClass(
      "min-h-11",
      "shrink-0",
    );
    unmount();

    renderShell({
      initialEntry: "/conversations/conv-2",
      conversations: SAMPLE_CONVERSATIONS,
      user: { ...BASE_USER, display_name: longEmojiName },
      width: 320,
    });

    const activeMain = screen.getByRole("main", { name: "Active conversation" });
    const activeHeader = within(activeMain).getByRole("banner");
    expect(within(activeHeader).getByRole("button", { name: "Back" })).toHaveClass(
      "min-h-11",
      "min-w-11",
      "shrink-0",
    );
    expect(
      within(activeHeader).getByRole("heading", { level: 1, name: SAMPLE_CONVERSATIONS[1]!.title }),
    ).toHaveClass("min-w-0", "flex-1", "truncate");
  });
});

function createControllableViewport(initialWidth: number) {
  let currentWidth = initialWidth;
  const listeners = new Set<(event: MediaQueryListEvent) => void>();

  const applyWidth = (width: number) => {
    currentWidth = width;
    Object.defineProperty(window, "innerWidth", {
      configurable: true,
      writable: true,
      value: width,
    });
  };

  applyWidth(initialWidth);

  vi.stubGlobal("matchMedia", (query: string) => ({
    get matches() {
      return query === "(min-width: 768px)" ? currentWidth >= 768 : false;
    },
    media: query,
    onchange: null,
    addEventListener: (_type: string, listener: (event: MediaQueryListEvent) => void) => {
      listeners.add(listener);
    },
    removeEventListener: (_type: string, listener: (event: MediaQueryListEvent) => void) => {
      listeners.delete(listener);
    },
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(() => true),
  }));

  return {
    resizeTo(width: number) {
      applyWidth(width);
      const matches = width >= 768;
      act(() => {
        for (const listener of listeners) {
          listener({ matches, media: "(min-width: 768px)" } as MediaQueryListEvent);
        }
      });
    },
  };
}

describe("AppShell mobile focus, cold direct-link Back, and resize preservation (T018)", () => {
  it("moves focus to active conversation h1 when opening on mobile and restores focus to originating row on Back", async () => {
    const user = userEvent.setup();
    renderShell({
      initialEntry: "/",
      conversations: SAMPLE_CONVERSATIONS,
      width: 390,
    });

    const firstRow = screen.getByRole("button", { name: "Maya Chen" });
    await user.click(firstRow);

    const activeHeading = await screen.findByRole("heading", { level: 1, name: "Maya Chen" });
    await waitFor(() => {
      expect(activeHeading).toHaveFocus();
    });

    await user.click(screen.getByRole("button", { name: "Back" }));

    const restoredRow = await screen.findByRole("button", { name: "Maya Chen" });
    await waitFor(() => {
      expect(restoredRow).toHaveFocus();
    });
  });

  it("moves focus to active conversation h1 when resizing from desktop to mobile with a conversation open", async () => {
    const viewport = createControllableViewport(1280);
    renderShell({
      initialEntry: "/conversations/conv-1",
      conversations: SAMPLE_CONVERSATIONS,
      skipViewportSetup: true,
    });

    expect(screen.getByRole("complementary", { name: "Conversations" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Maya Chen" })).not.toHaveFocus();

    viewport.resizeTo(390);

    expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
    const activeHeading = screen.getByRole("heading", { level: 1, name: "Maya Chen" });
    await waitFor(() => {
      expect(activeHeading).toHaveFocus();
    });
  });

  it("falls back focus to the list container when the originating conversation row is no longer present on mobile Back", async () => {
    const user = userEvent.setup();
    const { rerenderConversations } = renderShell({
      initialEntry: "/",
      conversations: SAMPLE_CONVERSATIONS,
      width: 390,
    });

    await user.click(screen.getByRole("button", { name: SAMPLE_CONVERSATIONS[1]!.title }));
    const activeHeading = await screen.findByRole("heading", {
      level: 1,
      name: SAMPLE_CONVERSATIONS[1]!.title,
    });
    await waitFor(() => {
      expect(activeHeading).toHaveFocus();
    });

    act(() => {
      fireEvent.click(screen.getByRole("button", { name: "Back" }));
      rerenderConversations([SAMPLE_CONVERSATIONS[0]!]);
    });

    const listNav = await screen.findByRole("navigation", { name: "Conversation list" });
    expect(listNav).toHaveAttribute("tabindex", "-1");
    await waitFor(() => {
      expect(listNav).toHaveFocus();
    });
  });

  it("does not leave a stale focus-restore ID after desktop Escape when later resized to mobile", async () => {
    const viewport = createControllableViewport(1280);
    renderShell({
      initialEntry: "/conversations/conv-1",
      conversations: SAMPLE_CONVERSATIONS,
      skipViewportSetup: true,
    });

    fireEvent.keyDown(document.body, { key: "Escape" });
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Select a conversation" })).toBeInTheDocument();
    });

    viewport.resizeTo(390);

    const firstRow = screen.getByRole("button", { name: "Maya Chen" });
    expect(firstRow).not.toHaveFocus();
  });

  it("returns cold direct-link /conversations/conv-2 to / via replace on Back without exiting the app", async () => {
    const user = userEvent.setup();
    let latest: RouterSnapshot = { pathname: "/", key: "", state: null, navigationType: "POP" };

    renderShell({
      initialEntry: "/conversations/conv-2",
      conversations: SAMPLE_CONVERSATIONS,
      width: 390,
      onRouterUpdate: (snapshot) => {
        latest = snapshot;
      },
    });

    const activeHeading = screen.getByRole("heading", {
      level: 1,
      name: SAMPLE_CONVERSATIONS[1]!.title,
    });
    await waitFor(() => {
      expect(activeHeading).toHaveFocus();
    });

    await user.click(screen.getByRole("button", { name: "Back" }));
    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(latest.navigationType).toBe("REPLACE");
    expect(screen.getByRole("main", { name: "Conversations" })).toBeInTheDocument();
  });

  it("returns straight to / in one step on mobile via on-screen Back and browser Back after switching A->B", async () => {
    const user = userEvent.setup();
    let latest: RouterSnapshot = { pathname: "/", key: "", state: null, navigationType: "POP" };
    const navigateRef: { current: NavigateFunction | null } = { current: null };

    renderShell({
      initialEntry: "/",
      conversations: SAMPLE_CONVERSATIONS,
      width: 390,
      onRouterUpdate: (snapshot) => {
        latest = snapshot;
      },
      navigateRef,
    });

    // Open A then switch to B via navigate (simulating switching A->B with replace semantics)
    await user.click(screen.getByRole("button", { name: "Maya Chen" }));
    await waitFor(() => {
      expect(latest.pathname).toBe("/conversations/conv-1");
    });

    act(() => {
      navigateRef.current?.("/conversations/conv-2", {
        replace: true,
        state: { fromList: true },
      });
    });
    await waitFor(() => {
      expect(latest.pathname).toBe("/conversations/conv-2");
    });

    // On-screen Back pops directly to / in one step
    await user.click(screen.getByRole("button", { name: "Back" }));
    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(screen.getByRole("main", { name: "Conversations" })).toBeInTheDocument();

    // Open A, switch to B, then browser Back pops directly to / in one step
    await user.click(screen.getByRole("button", { name: "Maya Chen" }));
    await waitFor(() => {
      expect(latest.pathname).toBe("/conversations/conv-1");
    });
    act(() => {
      navigateRef.current?.("/conversations/conv-2", {
        replace: true,
        state: { fromList: true },
      });
    });
    await waitFor(() => {
      expect(latest.pathname).toBe("/conversations/conv-2");
    });

    act(() => {
      navigateRef.current?.(-1);
    });
    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(screen.getByRole("main", { name: "Conversations" })).toBeInTheDocument();
  });

  it("preserves both active and unselected states across dynamic desktop <-> mobile resizes", async () => {
    const viewport = createControllableViewport(1280);
    const { unmount } = renderShell({
      initialEntry: "/conversations/conv-1",
      conversations: SAMPLE_CONVERSATIONS,
      skipViewportSetup: true,
    });

    expect(screen.getByRole("complementary", { name: "Conversations" })).toBeInTheDocument();
    expect(screen.getByRole("main", { name: "Active conversation" })).toBeInTheDocument();

    viewport.resizeTo(390);
    expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
    expect(screen.getByRole("main", { name: "Active conversation" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Maya Chen" })).toBeInTheDocument();

    viewport.resizeTo(1280);
    expect(screen.getByRole("complementary", { name: "Conversations" })).toBeInTheDocument();
    expect(screen.getByRole("main", { name: "Active conversation" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Maya Chen" })).toBeInTheDocument();
    unmount();

    // Unselected state preserved across resize
    const unselectedViewport = createControllableViewport(1280);
    renderShell({
      initialEntry: "/",
      conversations: SAMPLE_CONVERSATIONS,
      skipViewportSetup: true,
    });
    expect(screen.getByRole("heading", { level: 1, name: "Select a conversation" })).toBeInTheDocument();

    unselectedViewport.resizeTo(390);
    expect(screen.getByRole("main", { name: "Conversations" })).toBeInTheDocument();
    expect(screen.queryByRole("main", { name: "Active conversation" })).not.toBeInTheDocument();

    unselectedViewport.resizeTo(1280);
    expect(screen.getByRole("complementary", { name: "Conversations" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Select a conversation" })).toBeInTheDocument();
  });

  it("displays the dismissible unavailable-conversation notice on mobile when redirected from an unknown conversation", async () => {
    const user = userEvent.setup();
    let latest: RouterSnapshot = { pathname: "/", key: "", state: null, navigationType: "POP" };

    renderShell({
      initialEntry: "/conversations/does-not-exist",
      conversations: SAMPLE_CONVERSATIONS,
      width: 390,
      onRouterUpdate: (snapshot) => {
        latest = snapshot;
      },
    });

    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(latest.state).toBeNull();

    const listMain = screen.getByRole("main", { name: "Conversations" });
    const alert = within(listMain).getByRole("status");
    expect(alert).toHaveTextContent("That conversation is not available.");
    expect(alert).not.toHaveTextContent("does-not-exist");

    await user.click(within(alert).getByRole("button", { name: "Dismiss notice" }));
    expect(screen.queryByText("That conversation is not available.")).not.toBeInTheDocument();
  });
});

function assertNoFakeOrProhibitedControls(container: HTMLElement) {
  expect(within(container).queryByRole("textbox")).not.toBeInTheDocument();
  expect(within(container).queryByRole("button", { name: /^all$/i })).not.toBeInTheDocument();
  expect(
    within(container).queryByRole("button", { name: /direct messages/i }),
  ).not.toBeInTheDocument();
  expect(within(container).queryByRole("button", { name: /^groups$/i })).not.toBeInTheDocument();
  expect(within(container).queryByRole("button", { name: /^unread$/i })).not.toBeInTheDocument();
  expect(within(container).queryByRole("button", { name: /new group/i })).not.toBeInTheDocument();
  expect(within(container).queryByRole("button", { name: /send/i })).not.toBeInTheDocument();
  expect(
    within(container).queryByRole("button", { name: /attach|upload|image|photo|file|voice|audio|call|video|sticker|gif|emoji/i }),
  ).not.toBeInTheDocument();
  expect(
    within(container).queryByRole("link", { name: /manage display name/i }),
  ).not.toBeInTheDocument();
  expect(
    within(container).queryByRole("button", { name: /manage display name/i }),
  ).not.toBeInTheDocument();
}

describe("AppShell calm empty states (T020)", () => {
  it("renders concise sidebar heading and calm right-panel guidance on desktop with zero conversations without duplication", () => {
    renderShell({ initialEntry: "/", conversations: [], width: 1280 });

    const sidebar = screen.getByRole("complementary", { name: "Conversations" });
    const main = screen.getByRole("main", { name: "Conversation" });

    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);

    const sidebarHeading = within(sidebar).getByRole("heading", {
      level: 2,
      name: "No conversations yet",
    });
    expect(sidebarHeading).toBeInTheDocument();

    // Sidebar empty body stays concise with no explanatory paragraph or duplicate controls.
    const sidebarEmptyBody = sidebarHeading.parentElement;
    expect(sidebarEmptyBody).not.toBeNull();
    expect(sidebarEmptyBody?.querySelector("p")).toBeNull();
    expect(within(sidebarEmptyBody!).queryByRole("link")).not.toBeInTheDocument();
    expect(within(sidebarEmptyBody!).queryByRole("button")).not.toBeInTheDocument();

    // Right panel renders calm explanatory guidance once without repeating "No conversations yet".
    const mainHeading = within(main).getByRole("heading", {
      level: 1,
      name: "Start a conversation",
    });
    expect(mainHeading).toBeInTheDocument();
    const guidance = within(main).getByText(
      "To start chatting, search for a person by name or @username in the sidebar.",
    );
    expect(guidance).toBeInTheDocument();
    expect(within(main).queryByText("No conversations yet")).not.toBeInTheDocument();
    expect(
      screen.getAllByText(
        "To start chatting, search for a person by name or @username in the sidebar.",
      ),
    ).toHaveLength(1);
    expect(screen.queryByText(/create a new group/i)).not.toBeInTheDocument();

    // Zero duplicate Account settings or Manage display name shortcuts inside empty state.
    const emptyStateContainer = mainHeading.parentElement;
    expect(emptyStateContainer).not.toBeNull();
    expect(
      within(emptyStateContainer!).queryByRole("link", { name: /account settings/i }),
    ).not.toBeInTheDocument();
    expect(
      within(emptyStateContainer!).queryByRole("button", { name: /account settings/i }),
    ).not.toBeInTheDocument();
    expect(
      within(emptyStateContainer!).queryByRole("link", { name: /manage display name/i }),
    ).not.toBeInTheDocument();
    expect(
      within(emptyStateContainer!).queryByRole("button", { name: /manage display name/i }),
    ).not.toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Account settings" })).toHaveLength(1);

    assertNoFakeOrProhibitedControls(document.body);
    expect(screen.queryByRole("navigation", { name: "Conversation list" })).not.toBeInTheDocument();
  });

  it("renders single-pane heading and calm guidance on mobile with zero conversations and no duplicate shortcuts", () => {
    renderShell({ initialEntry: "/", conversations: [], width: 390 });

    const listMain = screen.getByRole("main", { name: "Conversations" });
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(screen.queryByRole("complementary", { name: "Conversations" })).not.toBeInTheDocument();
    expect(screen.queryByRole("main", { name: "Active conversation" })).not.toBeInTheDocument();

    const header = within(listMain).getByRole("banner");
    expect(within(header).getByRole("link", { name: "Account settings" })).toBeInTheDocument();
    expect(within(header).getByRole("button", { name: "Sign out" })).toBeInTheDocument();

    const heading = within(listMain).getByRole("heading", {
      level: 1,
      name: "No conversations yet",
    });
    expect(heading).toBeInTheDocument();
    const guidance = within(listMain).getByText(
      "Search for a person above to start a direct message.",
    );
    expect(guidance).toBeInTheDocument();
    expect(screen.queryByText(/create a new group/i)).not.toBeInTheDocument();

    const emptyStateContainer = heading.parentElement;
    expect(emptyStateContainer).not.toBeNull();
    expect(
      within(emptyStateContainer!).queryByRole("link", { name: /account settings/i }),
    ).not.toBeInTheDocument();
    expect(
      within(emptyStateContainer!).queryByRole("button", { name: /account settings/i }),
    ).not.toBeInTheDocument();
    expect(
      within(emptyStateContainer!).queryByRole("link", { name: /manage display name/i }),
    ).not.toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Account settings" })).toHaveLength(1);

    assertNoFakeOrProhibitedControls(document.body);
    expect(screen.queryByRole("navigation", { name: "Conversation list" })).not.toBeInTheDocument();
  });

  it("renders calm unselected guidance on desktop when conversations exist with none selected", () => {
    renderShell({ initialEntry: "/", conversations: SAMPLE_CONVERSATIONS, width: 1280 });

    const sidebar = screen.getByRole("complementary", { name: "Conversations" });
    const main = screen.getByRole("main", { name: "Conversation" });

    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);

    const listNav = within(sidebar).getByRole("navigation", { name: "Conversation list" });
    expect(within(listNav).getByRole("button", { name: "Maya Chen" })).toBeInTheDocument();
    expect(
      within(listNav).getByRole("button", { name: SAMPLE_CONVERSATIONS[1]!.title }),
    ).toBeInTheDocument();

    const heading = within(main).getByRole("heading", {
      level: 1,
      name: "Select a conversation",
    });
    expect(heading).toBeInTheDocument();
    expect(
      within(main).getByText(
        "Select a conversation from the list, or search for a person by name or @username.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/create a new group/i)).not.toBeInTheDocument();

    const emptyStateContainer = heading.parentElement;
    expect(emptyStateContainer).not.toBeNull();
    expect(within(emptyStateContainer!).queryByRole("link")).not.toBeInTheDocument();
    expect(within(emptyStateContainer!).queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Account settings" })).toHaveLength(1);

    assertNoFakeOrProhibitedControls(document.body);
  });

  it("does not re-subscribe the Escape keydown listener when active conversation object reference changes for the same id", () => {
    const addSpy = vi.spyOn(window, "addEventListener");
    const removeSpy = vi.spyOn(window, "removeEventListener");

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const firstList: readonly ConversationSummary[] = [{ id: "conv-1", title: "Maya Chen" }];
    const secondList: readonly ConversationSummary[] = [{ id: "conv-1", title: "Maya Chen (Renamed)" }];

    const { rerender } = render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/conversations/conv-1"]}>
          <ConversationDataProvider value={firstList}>
            <Routes>
              <Route path="/conversations/:conversationId" element={<AppShell />} />
            </Routes>
          </ConversationDataProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const initialAdds = addSpy.mock.calls.filter(([type]) => type === "keydown").length;
    const initialRemoves = removeSpy.mock.calls.filter(([type]) => type === "keydown").length;
    expect(initialAdds).toBe(1);

    rerender(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/conversations/conv-1"]}>
          <ConversationDataProvider value={secondList}>
            <Routes>
              <Route path="/conversations/:conversationId" element={<AppShell />} />
            </Routes>
          </ConversationDataProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(addSpy.mock.calls.filter(([type]) => type === "keydown").length).toBe(initialAdds);
    expect(removeSpy.mock.calls.filter(([type]) => type === "keydown").length).toBe(initialRemoves);
  });
});

describe("AppShell direct messages and directory integration (US2 - T022)", () => {
  it("renders optional @username subtitle on DM rows and hides DM list while directory search is active", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/api/v1/users/search")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  id: "user-marco",
                  display_name: "Marco Diaz",
                  username: "marco_d",
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(JSON.stringify({ items: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );

    renderShell({
      initialEntry: "/",
      conversations: [
        {
          id: "dm-maya",
          title: "Maya Chen",
          partnerUsername: "maya_c",
          type: "dm",
        },
      ],
    });

    const sidebar = screen.getByRole("complementary", { name: "Conversations" });
    const searchInput = within(sidebar).getByRole("searchbox", { name: "Search users" });
    expect(within(sidebar).getByRole("button", { name: "Maya Chen" })).toBeInTheDocument();
    expect(within(sidebar).queryByText("@maya_c")).not.toBeInTheDocument();
    expect(within(sidebar).getByRole("navigation", { name: "Conversation list" })).toBeInTheDocument();

    await user.type(searchInput, "mar");

    expect(
      within(sidebar).queryByRole("navigation", { name: "Conversation list" }),
    ).not.toBeInTheDocument();

    const marcoButton = await within(sidebar).findByRole("button", { name: /Marco Diaz/i });
    expect(within(marcoButton).getByText("@marco_d")).toBeInTheDocument();
  });

  it("opens DM from directory search, clears search bar, updates cache, and preserves history rules", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/users/search")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "user-marco",
                display_name: "Marco Diaz",
                username: "marco_d",
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/api/v1/conversations/dm") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            created: true,
            conversation: {
              id: "dm-marco",
              type: "dm",
              partner: {
                id: "user-marco",
                display_name: "Marco Diaz",
                username: "marco_d",
              },
              created_at: "2026-12-26T14:00:00Z",
              last_message_at: null,
            },
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }
      if (/\/api\/v1\/conversations(\?|$)/.test(url)) {
        return new Response(JSON.stringify({ items: [], has_more: false, next_cursor: null }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ error: { code: "conversation_unavailable", message: "That conversation is not available.", field_errors: {} } }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    let latest: RouterSnapshot = { pathname: "/", key: "", state: null, navigationType: "POP" };
    useAuthStore.getState().setSession(BASE_SESSION);
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/"]}>
          <RouterProbe
            onUpdate={(snapshot) => {
              latest = snapshot;
            }}
          />
          <AppRouter />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const searchInput = await screen.findByRole("searchbox", { name: "Search users" });
    await user.type(searchInput, "mar");

    const marcoButton = await screen.findByRole("button", { name: /Marco Diaz/i });
    await user.click(marcoButton);

    await waitFor(() => {
      expect(latest.pathname).toBe("/conversations/dm-marco");
    });
    expect(latest.navigationType).toBe("PUSH");
    expect((latest.state as { fromList?: boolean } | null)?.fromList).toBe(true);
    expect(searchInput).toHaveValue("");

    await waitFor(() => {
      const listNav = screen.getByRole("navigation", { name: "Conversation list" });
      expect(within(listNav).getByRole("button", { name: /Marco Diaz/i })).toHaveAttribute(
        "aria-current",
        "page",
      );
    });
  });

  it("shows loading wait state during initial conversations fetch, opens 200 direct link, and redirects 404 with notice", async () => {
    let resolveList: ((value: Response) => void) | null = null;
    const listPromise = new Promise<Response>((resolve) => {
      resolveList = resolve;
    });

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/conversations")) {
          return listPromise;
        }
        if (url.endsWith("/api/v1/conversations/dm-shared")) {
          return new Response(
            JSON.stringify({
              id: "dm-shared",
              type: "dm",
              partner: {
                id: "user-sofia",
                display_name: "Sofia Rios",
                username: "Sofia_2026",
              },
              created_at: "2026-12-26T14:00:00Z",
              last_message_at: null,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(
          JSON.stringify({
            error: {
              code: "conversation_unavailable",
              message: "That conversation is not available.",
              field_errors: {},
            },
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    useAuthStore.getState().setSession(BASE_SESSION);
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/conversations/dm-shared"]}>
          <AppRouter />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getByText("Loading conversation...")).toBeInTheDocument();

    resolveList!(
      new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    expect(
      await screen.findByRole("heading", { level: 1, name: "Sofia Rios" }),
    ).toBeInTheDocument();

    cleanup();

    const queryClient2 = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/conversations")) {
          return new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(
          JSON.stringify({
            error: {
              code: "conversation_unavailable",
              message: "That conversation is not available.",
              field_errors: {},
            },
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    let latest: RouterSnapshot = { pathname: "", key: "", state: null, navigationType: "POP" };
    render(
      <QueryClientProvider client={queryClient2}>
        <MemoryRouter initialEntries={["/conversations/dm-missing"]}>
          <RouterProbe
            onUpdate={(snapshot) => {
              latest = snapshot;
            }}
          />
          <AppRouter />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(latest.pathname).toBe("/");
    });
    expect(await screen.findByText("That conversation is not available.")).toBeInTheDocument();
  });
});

describe("AppShell messaging feed and composer integration (Phase 6)", () => {
  beforeEach(() => {
    setViewportWidth(1280);
    useAuthStore.getState().setSession(BASE_SESSION);
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
    useAuthStore.getState().reset();
    vi.unstubAllGlobals();
  });

  it("displays partner @username below h1 on mobile while preserving h1 focus and Back restoration", async () => {
    const user = userEvent.setup();
    const dmConversations: readonly ConversationSummary[] = [
      { id: "dm-1", title: "Marco Diaz", partnerUsername: "marco_d", type: "dm" },
    ];

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/messages")) {
          return new Response(
            JSON.stringify({ items: [], has_more: false, next_cursor: null }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(JSON.stringify({ items: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );

    renderShell({ initialEntry: "/", conversations: dmConversations, width: 390 });

    const listButton = screen.getByRole("button", { name: /Marco Diaz/i });
    await user.click(listButton);

    const heading = await screen.findByRole("heading", { level: 1, name: "Marco Diaz" });
    expect(heading).toHaveFocus();

    const header = heading.closest("header");
    expect(header).not.toBeNull();
    expect(within(header!).getByText("@marco_d")).toBeInTheDocument();
    expect(
      await screen.findByText("No messages yet. Say hello to start the conversation."),
    ).toBeInTheDocument();

    const backButton = screen.getByRole("button", { name: "Back" });
    await user.click(backButton);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Marco Diaz/i })).toHaveFocus();
    });
  });

  it("renders real DM messages in MessageFeed, loads older messages, and sends a new message via MessageComposer", async () => {
    const user = userEvent.setup();
    const dmConversations: readonly ConversationSummary[] = [
      { id: "dm-2", title: "Sofia Rios", partnerUsername: "Sofia_2026", type: "dm" },
    ];

    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/conversations/dm-2/messages") && init?.method === "POST") {
        const parsed = JSON.parse(String(init.body)) as { body: string };
        return new Response(
          JSON.stringify({
            id: "msg-3",
            seq: 3,
            conversation_id: "dm-2",
            sender_id: BASE_USER.id,
            sender_display_name: BASE_USER.display_name,
            body: parsed.body,
            created_at: new Date().toISOString(),
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes("/api/v1/conversations/dm-2/messages") && url.includes("before=cursor-1")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "msg-1",
                seq: 1,
                conversation_id: "dm-2",
                sender_id: "user-sofia",
                sender_display_name: "Sofia Rios",
                body: "First older message",
                created_at: "2026-12-20T12:00:00Z",
              },
            ],
            has_more: false,
            next_cursor: null,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes("/api/v1/conversations/dm-2/messages")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "msg-2",
                seq: 2,
                conversation_id: "dm-2",
                sender_id: "user-sofia",
                sender_display_name: "Sofia Rios",
                body: "Latest message from Sofia",
                created_at: "2026-12-21T14:05:00Z",
              },
            ],
            has_more: true,
            next_cursor: "cursor-1",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      return new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    vi.stubGlobal("fetch", fetchMock);

    renderShell({ initialEntry: "/conversations/dm-2", conversations: dmConversations, width: 1280 });

    expect(await screen.findByText("Latest message from Sofia")).toBeInTheDocument();
    // DM bubbles omit sender display name even though the header shows it once.
    const feedLog = screen.getByRole("log", { name: "Messages" });
    expect(within(feedLog).queryByText("Sofia Rios")).not.toBeInTheDocument();

    const loadOlder = screen.getByRole("button", { name: "Load older messages" });
    await user.click(loadOlder);
    expect(await screen.findByText("First older message")).toBeInTheDocument();

    const composer = screen.getByRole("textbox", { name: "Message" });
    await user.type(composer, "Hello Sofia!");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("Hello Sofia!")).toBeInTheDocument();
    expect(composer).toHaveValue("");
  });

  it("resets scroll to the bottom when switching between two cached conversations", async () => {
    const user = userEvent.setup();
    const dmConversations: readonly ConversationSummary[] = [
      { id: "dm-a", title: "Alice Lane", partnerUsername: "alice_l", type: "dm" },
      { id: "dm-b", title: "Bruno Vega", partnerUsername: "bruno_v", type: "dm" },
    ];

    const originalScrollHeight = Object.getOwnPropertyDescriptor(
      HTMLElement.prototype,
      "scrollHeight",
    );
    Object.defineProperty(HTMLElement.prototype, "scrollHeight", {
      configurable: true,
      get() {
        return this.dataset?.testid === "message-feed-scroll" ? 1200 : 0;
      },
    });

    try {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
          const url = String(input);
          if (url.includes("/api/v1/conversations/dm-a/messages")) {
            return new Response(
              JSON.stringify({
                items: [
                  {
                    id: "msg-a2",
                    seq: 2,
                    conversation_id: "dm-a",
                    sender_id: "user-alice",
                    sender_display_name: "Alice Lane",
                    body: "Latest from Alice",
                    created_at: "2026-12-21T14:05:00Z",
                  },
                  {
                    id: "msg-a1",
                    seq: 1,
                    conversation_id: "dm-a",
                    sender_id: "user-alice",
                    sender_display_name: "Alice Lane",
                    body: "Older from Alice",
                    created_at: "2026-12-21T14:00:00Z",
                  },
                ],
                has_more: false,
                next_cursor: null,
              }),
              { status: 200, headers: { "Content-Type": "application/json" } },
            );
          }

          if (url.includes("/api/v1/conversations/dm-b/messages")) {
            return new Response(
              JSON.stringify({
                items: [
                  {
                    id: "msg-b2",
                    seq: 4,
                    conversation_id: "dm-b",
                    sender_id: "user-bruno",
                    sender_display_name: "Bruno Vega",
                    body: "Latest from Bruno",
                    created_at: "2026-12-21T15:05:00Z",
                  },
                  {
                    id: "msg-b1",
                    seq: 3,
                    conversation_id: "dm-b",
                    sender_id: "user-bruno",
                    sender_display_name: "Bruno Vega",
                    body: "Older from Bruno",
                    created_at: "2026-12-21T15:00:00Z",
                  },
                ],
                has_more: false,
                next_cursor: null,
              }),
              { status: 200, headers: { "Content-Type": "application/json" } },
            );
          }

          return new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }),
      );

      renderShell({ initialEntry: "/conversations/dm-a", conversations: dmConversations, width: 1280 });

      expect(await screen.findByText("Latest from Alice")).toBeInTheDocument();
      const feedA = screen.getByTestId("message-feed-scroll");
      expect(feedA.scrollTop).toBe(1200);

      // Simulate user scrolling up in Alice's conversation.
      feedA.scrollTop = 100;
      fireEvent.scroll(feedA);
      expect(feedA.scrollTop).toBe(100);

      // Switch to Bruno's conversation (now both will be cached).
      await user.click(screen.getByRole("button", { name: /Bruno Vega/i }));
      expect(await screen.findByText("Latest from Bruno")).toBeInTheDocument();
      const feedB = screen.getByTestId("message-feed-scroll");
      expect(feedB).not.toBe(feedA);
      expect(feedB.scrollTop).toBe(1200);

      // Scroll up in Bruno's conversation too, then switch back to cached Alice.
      feedB.scrollTop = 50;
      fireEvent.scroll(feedB);

      await user.click(screen.getByRole("button", { name: /Alice Lane/i }));
      expect(await screen.findByText("Latest from Alice")).toBeInTheDocument();
      const feedARevisited = screen.getByTestId("message-feed-scroll");
      expect(feedARevisited).not.toBe(feedB);
      expect(feedARevisited.scrollTop).toBe(1200);
    } finally {
      if (originalScrollHeight) {
        Object.defineProperty(HTMLElement.prototype, "scrollHeight", originalScrollHeight);
      } else {
        delete (HTMLElement.prototype as { scrollHeight?: number }).scrollHeight;
      }
    }
  });
});

describe("AppShell strict text-only media rejection (US5 - T054)", () => {
  beforeEach(() => {
    setViewportWidth(1280);
    useAuthStore.getState().setSession(BASE_SESSION);
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
    useAuthStore.getState().reset();
    vi.unstubAllGlobals();
  });

  it("rejects dragged and dropped single or multiple media files anywhere in ConversationPanel with one dismissible polite notice", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/messages")) {
        return new Response(
          JSON.stringify({ items: [], has_more: false, next_cursor: null }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    renderShell({
      initialEntry: "/conversations/dm-media",
      conversations: [{ id: "dm-media", title: "Marco Diaz", partnerUsername: "marco_d", type: "dm" }],
      width: 1280,
    });

    const panel = await screen.findByRole("main", { name: "Active conversation" });
    const composer = screen.getByRole("textbox", { name: "Message" });

    const cases = [
      { target: panel, files: [new File(["img"], "photo.png", { type: "image/png" })] },
      { target: composer, files: [new File(["doc"], "notes.pdf", { type: "application/pdf" })] },
      { target: panel, files: [new File(["aud"], "clip.mp3", { type: "audio/mpeg" })] },
      { target: panel, files: [new File(["vid"], "movie.mp4", { type: "video/mp4" })] },
      {
        target: panel,
        files: [
          new File(["a"], "one.png", { type: "image/png" }),
          new File(["b"], "two.pdf", { type: "application/pdf" }),
        ],
      },
    ];

    for (const testCase of cases) {
      const dataTransfer = {
        types: ["Files"],
        files: testCase.files,
        items: testCase.files.map((file) => ({ kind: "file", type: file.type })),
      };

      const dragOverNotPrevented = fireEvent.dragOver(testCase.target, { dataTransfer });
      expect(dragOverNotPrevented).toBe(false);

      const dropNotPrevented = fireEvent.drop(testCase.target, { dataTransfer });
      expect(dropNotPrevented).toBe(false);

      const notices = screen.getAllByText("Only text messages are supported.");
      expect(notices).toHaveLength(1);
      expect(notices[0]!.closest('[role="status"]')).not.toBeNull();
    }

    // Zero POST uploads/messages occurred.
    const postCalls = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === "POST",
    );
    expect(postCalls).toHaveLength(0);

    // Dismissible notice clears cleanly.
    const dismissButton = screen.getByRole("button", { name: "Dismiss notice" });
    expect(dismissButton.className).toContain("min-h-11");
    expect(dismissButton.className).toContain("min-w-11");
    await user.click(dismissButton);
    expect(screen.queryByText("Only text messages are supported.")).not.toBeInTheDocument();
  });

  it("shows the single dismissible polite notice when pasting media into MessageComposer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/messages")) {
          return new Response(
            JSON.stringify({ items: [], has_more: false, next_cursor: null }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(JSON.stringify({ items: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );

    renderShell({
      initialEntry: "/conversations/dm-paste-shell",
      conversations: [
        { id: "dm-paste-shell", title: "Sofia Rios", partnerUsername: "Sofia_2026", type: "dm" },
      ],
      width: 1280,
    });

    const composer = await screen.findByRole("textbox", { name: "Message" });
    fireEvent.change(composer, { target: { value: "Existing draft" } });

    const notPrevented = fireEvent.paste(composer, {
      clipboardData: {
        files: [new File(["img"], "shot.png", { type: "image/png" })],
        items: [
          { kind: "string", type: "text/plain" },
          { kind: "file", type: "image/png" },
        ],
        getData: (type: string) => (type === "text/plain" ? "extra" : ""),
      },
    });

    expect(notPrevented).toBe(false);
    expect(composer).toHaveValue("Existing draft");
    const notice = screen.getByText("Only text messages are supported.");
    expect(notice.closest('[role="status"]')).not.toBeNull();
  });

  it("rejects non-text media pasted outside MessageComposer inside ConversationPanel", async () => {
    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/messages")) {
        return new Response(
          JSON.stringify({ items: [], has_more: false, next_cursor: null }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(JSON.stringify({ items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    renderShell({
      initialEntry: "/conversations/dm-paste-panel",
      conversations: [
        { id: "dm-paste-panel", title: "Marco Diaz", partnerUsername: "marco_d", type: "dm" },
      ],
      width: 1280,
    });

    const panel = await screen.findByRole("main", { name: "Active conversation" });
    const feed = await screen.findByTestId("message-feed-scroll");

    const notPrevented = fireEvent.paste(feed, {
      clipboardData: {
        types: ["Files"],
        files: [new File(["img"], "pasted.png", { type: "image/png" })],
        items: [{ kind: "file", type: "image/png" }],
        getData: () => "",
      },
    });

    expect(notPrevented).toBe(false);
    const notices = within(panel).getAllByText("Only text messages are supported.");
    expect(notices).toHaveLength(1);
    expect(notices[0]!.closest('[role="status"]')).not.toBeNull();

    const postCalls = fetchMock.mock.calls.filter(
      ([, init]) => (init as RequestInit | undefined)?.method === "POST",
    );
    expect(postCalls).toHaveLength(0);
  });

  it("renders zero prohibited controls across sidebar, header, and active DM panel", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/messages")) {
          return new Response(
            JSON.stringify({ items: [], has_more: false, next_cursor: null }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(JSON.stringify({ items: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );

    const { container } = renderShell({
      initialEntry: "/conversations/dm-clean",
      conversations: [{ id: "dm-clean", title: "Marco Diaz", partnerUsername: "marco_d", type: "dm" }],
      width: 1280,
    });

    await screen.findByRole("main", { name: "Active conversation" });

    expect(container.querySelector('input[type="file"]')).toBeNull();
    expect(screen.queryByRole("button", { name: /^all$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /direct messages/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^groups$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^unread$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /new group/i })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", {
        name: /attach|upload|image|photo|file|voice|record|audio|sticker|gif|call|video|reaction|emoji|pin|disappear|reply|thread|bold|italic|format/i,
      }),
    ).not.toBeInTheDocument();
  });
});
