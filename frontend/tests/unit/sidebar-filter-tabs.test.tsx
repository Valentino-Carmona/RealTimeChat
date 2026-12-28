import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { UserProfile } from "@/features/accounts/types";
import { SidebarFilterTabs } from "@/features/conversations/components/SidebarFilterTabs";
import type { SidebarFilter } from "@/features/conversations/types";
import { AppShell } from "@/features/shell/AppShell";
import { ShellSidebar } from "@/features/shell/components/ShellSidebar";
import {
  ConversationDataProvider,
  type ConversationSummary,
} from "@/features/shell/conversation-data";
import { useAuthStore } from "@/lib/auth-store";

vi.mock("@/lib/api-client", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api-client")>("@/lib/api-client");
  return {
    ...actual,
    apiRequest: vi.fn(async () => ({ items: [], has_more: false })),
  };
});

const CURRENT_USER: UserProfile = {
  id: "user-me",
  display_name: "Alice Vance",
  username: "alice_v",
  email: "alice@example.com",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
}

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

function renderSidebarWithFilter(
  conversations: readonly ConversationSummary[],
  activeFilter: SidebarFilter,
  viewportMode: "desktop" | "mobile",
  onFilterChange = vi.fn(),
) {
  return render(
    <MemoryRouter>
      <ShellSidebar
        user={CURRENT_USER}
        conversations={conversations}
        activeConversationId={null}
        viewportMode={viewportMode}
        isSigningOut={false}
        onSelectConversation={vi.fn()}
        onSignOut={vi.fn()}
        activeFilter={activeFilter}
        onFilterChange={onFilterChange}
      />
    </MemoryRouter>,
  );
}

function MockSettingsRoute() {
  const navigate = useNavigate();
  return (
    <main>
      <h1>Account settings</h1>
      <button type="button" onClick={() => navigate("/")}>
        Back to app
      </button>
    </main>
  );
}

describe("SidebarFilterTabs", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders exact labels in order with aria-pressed, min-h-11 targets, and 320px-safe wrapping", () => {
    const onChange = vi.fn();
    render(<SidebarFilterTabs value="all" onChange={onChange} />);

    const group = screen.getByRole("group", { name: "Filter conversations" });
    expect(group.className).toContain("flex-wrap");

    const buttons = within(group).getAllByRole("button");
    expect(buttons.map((button) => button.textContent)).toEqual([
      "All",
      "Direct messages",
      "Groups",
      "Unread",
    ]);

    expect(buttons[0]!.getAttribute("aria-pressed")).toBe("true");
    expect(buttons[1]!.getAttribute("aria-pressed")).toBe("false");
    expect(buttons[2]!.getAttribute("aria-pressed")).toBe("false");
    expect(buttons[3]!.getAttribute("aria-pressed")).toBe("false");

    for (const button of buttons) {
      expect(button.className).toContain("min-h-11");
    }

    fireEvent.click(buttons[3]!);
    expect(onChange).toHaveBeenCalledWith("unread");
  });
});

describe("ShellSidebar tailored filter empty states and Groups seam", () => {
  afterEach(() => {
    cleanup();
  });

  const cases: Array<{
    filter: SidebarFilter;
    heading: string;
    description?: string;
  }> = [
    {
      filter: "all",
      heading: "No conversations yet",
    },
    {
      filter: "dm",
      heading: "No direct messages yet",
      description: "Search for someone above to start a conversation.",
    },
    {
      filter: "groups",
      heading: "No groups yet",
      description: "Groups will appear here when you join one.",
    },
    {
      filter: "unread",
      heading: "You're all caught up",
      description: "No unread conversations right now.",
    },
  ];

  it.each(cases)(
    "renders h2 empty state for $filter on desktop inside aside",
    ({ filter, heading, description }) => {
      renderSidebarWithFilter([], filter, "desktop");

      const headingEl = screen.getByRole("heading", { level: 2, name: heading });
      expect(headingEl).toBeTruthy();
      expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
      if (description) {
        expect(screen.getByText(description)).toBeTruthy();
      }
    },
  );

  it.each(cases)(
    "renders single h1 empty state for $filter on mobile inside main",
    ({ filter, heading, description }) => {
      renderSidebarWithFilter([], filter, "mobile");

      const h1s = screen.getAllByRole("heading", { level: 1 });
      expect(h1s).toHaveLength(1);
      expect(h1s[0]!.textContent).toBe(heading);
      if (description) {
        expect(screen.getByText(description)).toBeTruthy();
      }
    },
  );

  it("renders populated Groups seam conversations cleanly when present", () => {
    const groupConversation: ConversationSummary = {
      id: "grp-1",
      title: "Platform Squad",
      type: "group",
      lastMessagePreview: "Deploy is green",
      lastMessageSenderId: "user-me",
      unreadCount: 2,
    };

    renderSidebarWithFilter([groupConversation], "groups", "desktop");

    const row = screen.getByRole("button", { name: /Platform Squad/i });
    expect(row.textContent).toContain("Deploy is green");
    expect(row.textContent).not.toContain("You: ");
    expect(screen.getByLabelText("2 unread messages").textContent).toBe("2");
    expect(screen.queryByText("No groups yet")).toBeNull();
  });
});

describe("AppShell quick filter lifecycle", () => {
  beforeEach(() => {
    useAuthStore.setState({
      status: "authenticated",
      accessToken: "test-token",
      user: CURRENT_USER,
    });
    setViewportWidth(1280);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    useAuthStore.setState({
      status: "unauthenticated",
      accessToken: null,
      user: null,
    });
  });

  it("preserves active filter across conversation switching and mobile Back, and resets on remount from settings", () => {
    const conversations: ConversationSummary[] = [
      {
        id: "dm-unread",
        title: "Bob Unread",
        partnerUsername: "bob_u",
        type: "dm",
        lastMessagePreview: "Ping",
        lastMessageSenderId: "user-bob",
        unreadCount: 3,
      },
      {
        id: "dm-read",
        title: "Carol Read",
        partnerUsername: "carol_r",
        type: "dm",
        lastMessagePreview: "Done",
        lastMessageSenderId: "user-carol",
        unreadCount: 0,
      },
    ];

    setViewportWidth(390);
    const queryClient = createTestQueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route
              element={
                <ConversationDataProvider value={conversations}>
                  <AppShell />
                </ConversationDataProvider>
              }
            >
              <Route path="/" element={null} />
              <Route path="/conversations/:conversationId" element={null} />
            </Route>
            <Route path="/settings" element={<MockSettingsRoute />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    // Select "Unread" filter — only Bob Unread remains visible.
    fireEvent.click(screen.getByRole("button", { name: "Unread" }));
    expect(screen.getByRole("button", { name: "Unread" }).getAttribute("aria-pressed")).toBe(
      "true",
    );
    expect(screen.getByRole("button", { name: /^Bob Unread/i })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Carol Read/i })).toBeNull();

    // Open conversation on mobile and return via Back — filter must stay "Unread".
    fireEvent.click(screen.getByRole("button", { name: /^Bob Unread/i }));
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByRole("button", { name: "Unread" }).getAttribute("aria-pressed")).toBe(
      "true",
    );
    expect(screen.queryByRole("button", { name: /^Carol Read/i })).toBeNull();

    // Navigate to /settings and return via "Back to app" — shell remounts and resets to "All".
    fireEvent.click(screen.getByRole("link", { name: "Account settings" }));
    fireEvent.click(screen.getByRole("button", { name: "Back to app" }));
    expect(screen.getByRole("button", { name: "All" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: /^Carol Read/i })).toBeTruthy();
  });
});
