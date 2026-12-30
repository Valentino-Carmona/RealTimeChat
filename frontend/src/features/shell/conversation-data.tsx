import { createContext, useContext, type JSX, type ReactNode } from "react";
import type { PartnerPresence } from "@/features/conversations/types";

export interface ConversationSummary {
  readonly id: string;
  readonly title: string;
  readonly partnerId?: string;
  readonly partnerUsername?: string;
  readonly type?: "dm" | "group";
  readonly effectiveActivityAt?: string;
  readonly lastMessagePreview?: string | null;
  readonly lastMessageSenderId?: string | null;
  readonly lastMessageSenderDisplayName?: string | null;
  readonly lastMessageKind?: "user_message" | "system_notice" | null;
  readonly unreadCount?: number;
  readonly firstUnreadSeq?: number | null;
  readonly lastReadSeq?: number | null;
  readonly isBlockedByMe?: boolean;
  readonly lastMessageIsDeleted?: boolean;
  readonly canModifyMessages?: boolean;
  readonly groupDescription?: string | null;
  readonly activeMemberCount?: number | null;
  readonly viewerRole?: "admin" | "member" | null;
  readonly membershipStatus?: "active" | "left" | "removed" | null;
  readonly partnerPresence?: PartnerPresence | null;
}

export interface ConversationDataProviderProps {
  readonly value: readonly ConversationSummary[];
  readonly children: ReactNode;
}

const EMPTY_CONVERSATIONS: readonly ConversationSummary[] = Object.freeze([]);

const ConversationDataContext = createContext<readonly ConversationSummary[] | null>(null);

export function ConversationDataProvider({
  value,
  children,
}: ConversationDataProviderProps): JSX.Element {
  return (
    <ConversationDataContext.Provider value={value}>{children}</ConversationDataContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useHasConversationDataProvider(): boolean {
  return useContext(ConversationDataContext) !== null;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useConversations(): readonly ConversationSummary[] {
  const contextValue = useContext(ConversationDataContext);
  return contextValue ?? EMPTY_CONVERSATIONS;
}
