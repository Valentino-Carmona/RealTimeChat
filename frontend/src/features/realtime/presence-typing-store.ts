import { create } from "zustand";
import type { PartnerPresence } from "@/features/conversations/types";
import type { RealtimeClientFrame } from "@/features/realtime/types";

export interface TypingUser {
  readonly userId: string;
  readonly displayName: string;
}

export type WsFrameSender = (frame: RealtimeClientFrame) => boolean;

export interface PresenceTypingStoreState {
  presenceByUserId: Record<string, PartnerPresence | null>;
  typingByConversationId: Record<string, readonly TypingUser[]>;
  wsFrameSender: WsFrameSender | null;
  setPresence: (userId: string, presence: PartnerPresence | null) => void;
  setTypers: (conversationId: string, typers: readonly TypingUser[]) => void;
  removeTyper: (conversationId: string, userId: string) => void;
  clearTypingForConversation: (conversationId: string) => void;
  clearAllTyping: () => void;
  clearAllPresence: () => void;
  setWsFrameSender: (sender: WsFrameSender | null) => void;
  sendWsFrame: (frame: RealtimeClientFrame) => boolean;
  reset: () => void;
}

export const usePresenceTypingStore = create<PresenceTypingStoreState>((set, get) => ({
  presenceByUserId: {},
  typingByConversationId: {},
  wsFrameSender: null,
  setPresence: (userId, presence) =>
    set((state) => ({
      presenceByUserId: {
        ...state.presenceByUserId,
        [userId]: presence,
      },
    })),
  setTypers: (conversationId, typers) =>
    set((state) => ({
      typingByConversationId: {
        ...state.typingByConversationId,
        [conversationId]: typers,
      },
    })),
  removeTyper: (conversationId, userId) =>
    set((state) => {
      const current = state.typingByConversationId[conversationId];
      if (!current || !current.some((typer) => typer.userId === userId)) {
        return state;
      }
      return {
        typingByConversationId: {
          ...state.typingByConversationId,
          [conversationId]: current.filter((typer) => typer.userId !== userId),
        },
      };
    }),
  clearTypingForConversation: (conversationId) =>
    set((state) => {
      if (!(conversationId in state.typingByConversationId)) {
        return state;
      }
      const next = { ...state.typingByConversationId };
      delete next[conversationId];
      return { typingByConversationId: next };
    }),
  clearAllTyping: () => set({ typingByConversationId: {} }),
  clearAllPresence: () => set({ presenceByUserId: {} }),
  setWsFrameSender: (sender) => set({ wsFrameSender: sender }),
  sendWsFrame: (frame) => {
    const sender = get().wsFrameSender;
    if (!sender) {
      return false;
    }
    return sender(frame);
  },
  reset: () => set({ presenceByUserId: {}, typingByConversationId: {}, wsFrameSender: null }),
}));
