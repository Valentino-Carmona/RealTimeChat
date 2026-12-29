import { create } from "zustand";

export interface RealtimeControlStoreState {
  clearGenerationById: Record<string, number>;
  hiddenHandler: ((conversationId: string) => void) | null;
  groupDrawerCloseHandler: ((conversationId: string) => void) | null;
  bumpClearGeneration: (conversationId: string) => void;
  registerHiddenHandler: (handler: ((conversationId: string) => void) | null) => void;
  notifyConversationHidden: (conversationId: string) => void;
  registerGroupDrawerCloseHandler: (handler: ((conversationId: string) => void) | null) => void;
  notifyGroupDrawerClose: (conversationId: string) => void;
  reset: () => void;
}

export const useRealtimeControlStore = create<RealtimeControlStoreState>((set, get) => ({
  clearGenerationById: {},
  hiddenHandler: null,
  groupDrawerCloseHandler: null,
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
  reset: () => set({ clearGenerationById: {}, hiddenHandler: null, groupDrawerCloseHandler: null }),
}));
