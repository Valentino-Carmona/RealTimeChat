import { useCallback, useEffect, useRef } from "react";
import { usePresenceTypingStore } from "@/features/realtime/presence-typing-store";

const TYPING_REFRESH_INTERVAL_MS = 2_500;
const TYPING_IDLE_STOP_MS = 3_500;

export interface UseTypingEmitterOptions {
  conversationId: string;
  disabled?: boolean;
}

export function useTypingEmitter({ conversationId, disabled = false }: UseTypingEmitterOptions) {
  const isTypingRef = useRef(false);
  const lastSentAtRef = useRef<number>(0);
  const idleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const activeConversationIdRef = useRef(conversationId);

  const clearIdleTimer = useCallback(() => {
    if (idleTimerRef.current !== null) {
      clearTimeout(idleTimerRef.current);
      idleTimerRef.current = null;
    }
  }, []);

  const sendStop = useCallback(
    (targetConversationId: string) => {
      clearIdleTimer();
      if (!isTypingRef.current) {
        return;
      }
      isTypingRef.current = false;
      lastSentAtRef.current = 0;
      usePresenceTypingStore.getState().sendWsFrame({
        v: 1,
        type: "typing_stop",
        payload: { conversation_id: targetConversationId },
      });
    },
    [clearIdleTimer],
  );

  const stopTyping = useCallback(() => {
    sendStop(activeConversationIdRef.current);
  }, [sendStop]);

  const notifyTyping = useCallback(
    (draftValue: string) => {
      const targetId = activeConversationIdRef.current;
      if (disabled || !targetId || draftValue.length === 0) {
        sendStop(targetId);
        return;
      }

      const now = Date.now();
      if (!isTypingRef.current || now - lastSentAtRef.current >= TYPING_REFRESH_INTERVAL_MS) {
        isTypingRef.current = true;
        lastSentAtRef.current = now;
        usePresenceTypingStore.getState().sendWsFrame({
          v: 1,
          type: "typing_start",
          payload: { conversation_id: targetId },
        });
      }

      clearIdleTimer();
      idleTimerRef.current = setTimeout(() => {
        idleTimerRef.current = null;
        sendStop(targetId);
      }, TYPING_IDLE_STOP_MS);
    },
    [clearIdleTimer, disabled, sendStop],
  );

  useEffect(() => {
    const previousConversationId = activeConversationIdRef.current;
    if (previousConversationId !== conversationId) {
      sendStop(previousConversationId);
      activeConversationIdRef.current = conversationId;
    }
  }, [conversationId, sendStop]);

  useEffect(() => {
    return () => {
      sendStop(activeConversationIdRef.current);
    };
  }, [sendStop]);

  return { notifyTyping, stopTyping };
}
