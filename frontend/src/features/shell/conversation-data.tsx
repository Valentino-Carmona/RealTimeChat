import { createContext, useContext, useEffect, useState, type JSX, type ReactNode } from "react";

declare global {
  interface ImportMetaEnv {
    readonly VITE_ENABLE_SHELL_TEST_SEAM?: string;
  }

  interface Window {
    __RTC_SHELL_TEST_CONVERSATIONS__?: unknown;
  }
}

export interface ConversationSummary {
  readonly id: string;
  readonly title: string;
}

export interface ConversationDataProviderProps {
  readonly value: readonly ConversationSummary[];
  readonly children: ReactNode;
}

const EMPTY_CONVERSATIONS: readonly ConversationSummary[] = Object.freeze([]);
const TEST_SEAM_CHANGE_EVENT = "rtc:test-conversations-change";

const ConversationDataContext = createContext<readonly ConversationSummary[] | null>(null);

function normalizeSeamConversations(raw: unknown): readonly ConversationSummary[] {
  if (!Array.isArray(raw)) {
    return EMPTY_CONVERSATIONS;
  }

  const seenIds = new Set<string>();
  const normalized: ConversationSummary[] = [];

  for (const item of raw) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      continue;
    }

    const candidate = item as { id?: unknown; title?: unknown };
    if (
      typeof candidate.id !== "string" ||
      candidate.id.trim().length === 0 ||
      typeof candidate.title !== "string" ||
      candidate.title.trim().length === 0
    ) {
      continue;
    }

    if (seenIds.has(candidate.id)) {
      continue;
    }

    seenIds.add(candidate.id);
    normalized.push({ id: candidate.id, title: candidate.title });
  }

  return normalized.length === 0 ? EMPTY_CONVERSATIONS : normalized;
}

function readTestSeamConversations(): readonly ConversationSummary[] {
  return normalizeSeamConversations(window.__RTC_SHELL_TEST_CONVERSATIONS__);
}

export function ConversationDataProvider({
  value,
  children,
}: ConversationDataProviderProps): JSX.Element {
  return (
    <ConversationDataContext.Provider value={value}>{children}</ConversationDataContext.Provider>
  );
}

// Keep import.meta.env reads inside the hook so vi.stubEnv works in Vitest while
// Vite still statically eliminates the test seam branch in production builds.
// eslint-disable-next-line react-refresh/only-export-components
export function useConversations(): readonly ConversationSummary[] {
  const contextValue = useContext(ConversationDataContext);
  const [seamConversations, setSeamConversations] = useState<readonly ConversationSummary[]>(() =>
    contextValue === null && import.meta.env.VITE_ENABLE_SHELL_TEST_SEAM === "true"
      ? readTestSeamConversations()
      : EMPTY_CONVERSATIONS,
  );

  useEffect(() => {
    if (contextValue !== null || import.meta.env.VITE_ENABLE_SHELL_TEST_SEAM !== "true") {
      return;
    }

    const handleChange = () => {
      setSeamConversations(readTestSeamConversations());
    };

    setSeamConversations(readTestSeamConversations());
    window.addEventListener(TEST_SEAM_CHANGE_EVENT, handleChange);
    return () => {
      window.removeEventListener(TEST_SEAM_CHANGE_EVENT, handleChange);
    };
  }, [contextValue]);

  if (contextValue !== null) {
    return contextValue;
  }

  if (import.meta.env.VITE_ENABLE_SHELL_TEST_SEAM === "true") {
    return seamConversations;
  }

  return EMPTY_CONVERSATIONS;
}
