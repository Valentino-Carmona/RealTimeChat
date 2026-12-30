import { create } from "zustand";

export interface RealtimeControlStoreState {
  clearGenerationById: Record<string, number>;
  hiddenHandler: ((conversationId: string) => void) | null;
  groupDrawerCloseHandler: ((conversationId: string) => void) | null;
  messageDetailsCloseHandler: ((conversationId: string) => void) | null;
  messageDetailsDeletedHandler: ((conversationId: string, messageId: string) => void) | null;
  bumpClearGeneration: (conversationId: string) => void;
  registerHiddenHandler: (handler: ((conversationId: string) => void) | null) => void;
  notifyConversationHidden: (conversationId: string) => void;
  registerGroupDrawerCloseHandler: (handler: ((conversationId: string) => void) | null) => void;
  notifyGroupDrawerClose: (conversationId: string) => void;
  registerMessageDetailsCloseHandler: (
    handler: ((conversationId: string) => void) | null,
  ) => void;
  notifyMessageDetailsClose: (conversationId: string) => void;
  registerMessageDetailsDeletedHandler: (
    handler: ((conversationId: string, messageId: string) => void) | null,
  ) => void;
  notifyMessageDetailsDeleted: (conversationId: string, messageId: string) => void;
  reset: () => void;
}

export const useRealtimeControlStore = create<RealtimeControlStoreState>((set, get) => ({
  clearGenerationById: {},
  hiddenHandler: null,
  groupDrawerCloseHandler: null,
  messageDetailsCloseHandler: null,
  messageDetailsDeletedHandler: null,
  bumpClearGeneration: (conversationId) =>
    set((state) => ({
      clearGenerationById: {
        ...state.clearGenerationById,
        [conversationId]: (state.clearGenerationById[conversationId] ?? 0) + 1,
      },
    })),
  registerHiddenHandler: (handler) => set({ hiddenHandler: handler }),
  notifyConversationHidden: (conversationId) => {
    get().hiddenHandler?.(conversationId);
  },
  registerGroupDrawerCloseHandler: (handler) => set({ groupDrawerCloseHandler: handler }),
  notifyGroupDrawerClose: (conversationId) => {
    get().groupDrawerCloseHandler?.(conversationId);
  },
  registerMessageDetailsCloseHandler: (handler) => set({ messageDetailsCloseHandler: handler }),
  notifyMessageDetailsClose: (conversationId) => {
    get().messageDetailsCloseHandler?.(conversationId);
  },
  registerMessageDetailsDeletedHandler: (handler) =>
    set({ messageDetailsDeletedHandler: handler }),
  notifyMessageDetailsDeleted: (conversationId, messageId) => {
    get().messageDetailsDeletedHandler?.(conversationId, messageId);
  },
  reset: () =>
    set({
      clearGenerationById: {},
      hiddenHandler: null,
      groupDrawerCloseHandler: null,
      messageDetailsCloseHandler: null,
      messageDetailsDeletedHandler: null,
    }),
}));
