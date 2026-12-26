import { create } from "zustand";

export interface DraftStoreState {
  drafts: Record<string, string>;
  getDraft: (conversationId: string) => string;
  setDraft: (conversationId: string, value: string) => void;
  clearDraft: (conversationId: string) => void;
  clearAllDrafts: () => void;
}

export const useDraftStore = create<DraftStoreState>((set, get) => ({
  drafts: {},
  getDraft: (conversationId) => get().drafts[conversationId] ?? "",
  setDraft: (conversationId, value) =>
    set((state) => {
      if (value.length === 0) {
        if (!(conversationId in state.drafts)) {
          return state;
        }
        const next = { ...state.drafts };
        delete next[conversationId];
        return { drafts: next };
      }
      return {
        drafts: {
          ...state.drafts,
          [conversationId]: value,
        },
      };
    }),
  clearDraft: (conversationId) =>
    set((state) => {
      if (!(conversationId in state.drafts)) {
        return state;
      }
      const next = { ...state.drafts };
      delete next[conversationId];
      return { drafts: next };
    }),
  clearAllDrafts: () => set({ drafts: {} }),
}));
