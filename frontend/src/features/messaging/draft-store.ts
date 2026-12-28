import { create } from "zustand";

export interface ReplyTargetSnapshot {
  readonly messageId: string;
  readonly seq: number;
  readonly senderId: string;
  readonly senderDisplayName: string;
  readonly bodySnippet: string;
}

export interface DraftStoreState {
  drafts: Record<string, string>;
  replyTargets: Record<string, ReplyTargetSnapshot>;
  getDraft: (conversationId: string) => string;
  setDraft: (conversationId: string, value: string) => void;
  clearDraft: (conversationId: string) => void;
  setReplyTarget: (conversationId: string, target: ReplyTargetSnapshot) => void;
  clearReplyTarget: (conversationId: string) => void;
  updateReplyTargetSnippet: (conversationId: string, messageId: string, bodySnippet: string) => void;
  clearAllDrafts: () => void;
}

export const useDraftStore = create<DraftStoreState>((set, get) => ({
  drafts: {},
  replyTargets: {},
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
      const hasDraft = conversationId in state.drafts;
      const hasReply = conversationId in state.replyTargets;
      if (!hasDraft && !hasReply) {
        return state;
      }
      const nextDrafts = hasDraft ? { ...state.drafts } : state.drafts;
      if (hasDraft) {
        delete nextDrafts[conversationId];
      }
      const nextReplies = hasReply ? { ...state.replyTargets } : state.replyTargets;
      if (hasReply) {
        delete nextReplies[conversationId];
      }
      return { drafts: nextDrafts, replyTargets: nextReplies };
    }),
  setReplyTarget: (conversationId, target) =>
    set((state) => ({
      replyTargets: {
        ...state.replyTargets,
        [conversationId]: target,
      },
    })),
  clearReplyTarget: (conversationId) =>
    set((state) => {
      if (!(conversationId in state.replyTargets)) {
        return state;
      }
      const nextReplies = { ...state.replyTargets };
      delete nextReplies[conversationId];
      return { replyTargets: nextReplies };
    }),
  updateReplyTargetSnippet: (conversationId, messageId, bodySnippet) =>
    set((state) => {
      const current = state.replyTargets[conversationId];
      if (!current || current.messageId !== messageId) {
        return state;
      }
      return {
        replyTargets: {
          ...state.replyTargets,
          [conversationId]: {
            ...current,
            bodySnippet,
          },
        },
      };
    }),
  clearAllDrafts: () => set({ drafts: {}, replyTargets: {} }),
}));
