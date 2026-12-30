import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { DaySeparator } from "@/features/messaging/components/DaySeparator";
import { JumpToLatestButton } from "@/features/messaging/components/JumpToLatestButton";
import { MessageBubble } from "@/features/messaging/components/MessageBubble";
import { SystemNotice } from "@/features/messaging/components/SystemNotice";
import { TypingIndicatorBubble } from "@/features/messaging/components/TypingIndicatorBubble";
import { UnreadDivider } from "@/features/messaging/components/UnreadDivider";
import { formatDaySeparatorLabel, getLocalDayKey } from "@/features/messaging/date-format";
import type { ConversationKind, FeedItem, UserMessageFeedItem } from "@/features/messaging/types";
import type { TypingUser } from "@/features/realtime/presence-typing-store";

const TOP_SCROLL_THRESHOLD_PX = 40;
const BOTTOM_STICK_THRESHOLD_PX = 120;

export interface MessageFeedProps {
  readonly conversationType: ConversationKind;
  readonly currentUserId: string;
  readonly items: readonly FeedItem[];
  readonly hasMore?: boolean;
  readonly isLoadingOlder?: boolean;
  readonly onLoadOlder?: () => void;
  readonly emptyPrompt?: string;
  readonly now?: Date;
  readonly initialFirstUnreadSeq?: number | null;
  readonly initialUnreadCount?: number;
  readonly ownSendSignal?: number;
  readonly onMarkRead?: (lastReadSeq: number) => void;
  readonly canModifyMessages?: boolean;
  readonly canReply?: boolean;
  readonly editingMessageId?: string | null;
  readonly highlightedMessageId?: string | null;
  readonly searchHighlightQuery?: string;
  readonly activeSearchMessageId?: string | null;
  readonly jumpNotice?: string | null;
  readonly onReply?: (item: UserMessageFeedItem) => void;
  readonly onJumpToMessage?: (messageId: string) => void;
  readonly onStartEdit?: (messageId: string) => void;
  readonly onSaveEdit?: (messageId: string, body: string) => Promise<void>;
  readonly onCancelEdit?: () => void;
  readonly onRequestDelete?: (messageId: string, triggerEl: HTMLElement | null) => void;
  readonly onOpenMessageDetails?: (
    item: UserMessageFeedItem,
    triggerEl: HTMLElement | null,
  ) => void;
  readonly onMediaRejected?: () => void;
  readonly onActionMenuOpenChange?: (open: boolean) => void;
  readonly typers?: readonly TypingUser[];
}

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function scrollToBottom(el: HTMLElement, behavior: ScrollBehavior): void {
  if (typeof el.scrollTo === "function") {
    el.scrollTo({ top: el.scrollHeight, behavior });
  } else {
    el.scrollTop = el.scrollHeight;
  }
}

export function MessageFeed({
  conversationType,
  currentUserId,
  items,
  hasMore = false,
  isLoadingOlder = false,
  onLoadOlder,
  emptyPrompt,
  now,
  initialFirstUnreadSeq = null,
  initialUnreadCount = 0,
  ownSendSignal = 0,
  onMarkRead,
  canModifyMessages = true,
  canReply = true,
  editingMessageId = null,
  highlightedMessageId = null,
  searchHighlightQuery,
  activeSearchMessageId = null,
  jumpNotice = null,
  onReply,
  onJumpToMessage,
  onStartEdit,
  onSaveEdit,
  onCancelEdit,
  onRequestDelete,
  onOpenMessageDetails,
  onMediaRejected,
  onActionMenuOpenChange,
  typers = [],
}: MessageFeedProps) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const didInitialScrollRef = useRef(false);
  const prevFirstItemIdRef = useRef<string | null>(null);
  const prevLastItemIdRef = useRef<string | null>(null);
  const prevScrollHeightRef = useRef<number>(0);
  const prevScrollTopRef = useRef<number>(0);

  // Visit-scoped read tracking state (captured once per mount; keyed by conversationId in AppShell).
  const visitFirstUnreadSeqRef = useRef<number | null>(initialFirstUnreadSeq);
  const visitUnreadCountRef = useRef<number>(initialUnreadCount);
  const hasMarkedInitialUnreadRef = useRef<boolean>(false);
  const unreadObserverFiredRef = useRef<boolean>(false);
  const highestSeenBottomSeqRef = useRef<number | null>(null);
  const lastRequestedReadSeqRef = useRef<number | null>(null);
  const pendingNewCountRef = useRef<number>(0);
  const prevOwnSendSignalRef = useRef<number>(ownSendSignal);

  const [dividerDismissed, setDividerDismissed] = useState(false);
  const [isScrolledUp, setIsScrolledUp] = useState(false);
  const [pendingNewCount, setPendingNewCount] = useState(0);

  const firstItem = items[0] ?? null;
  const firstItemId = firstItem?.id ?? null;
  const lastItem = items[items.length - 1] ?? null;
  const lastItemId = lastItem?.id ?? null;

  const visitFirstUnreadSeq = visitFirstUnreadSeqRef.current;
  const hasLoadedFirstUnread =
    visitFirstUnreadSeq !== null &&
    firstItem !== null &&
    (firstItem.seq <= visitFirstUnreadSeq || !hasMore);
  const hasUnloadedUnreadAbove = visitFirstUnreadSeq !== null && !hasLoadedFirstUnread;

  const dividerTargetMessageId = useMemo(() => {
    if (dividerDismissed || visitFirstUnreadSeq === null || !hasLoadedFirstUnread) {
      return null;
    }
    const target = items.find(
      (item) =>
        item.kind === "user_message" &&
        item.senderId !== currentUserId &&
        item.seq >= visitFirstUnreadSeq,
    );
    return target?.id ?? null;
  }, [currentUserId, dividerDismissed, hasLoadedFirstUnread, items, visitFirstUnreadSeq]);

  const emitMarkRead = useCallback(
    (seq: number) => {
      if (!onMarkRead || seq <= 0) {
        return;
      }
      if (lastRequestedReadSeqRef.current !== null && seq <= lastRequestedReadSeqRef.current) {
        return;
      }
      lastRequestedReadSeqRef.current = seq;
      onMarkRead(seq);
    },
    [onMarkRead],
  );

  const checkFirstUnreadInViewportByRect = useCallback(() => {
    if (
      !dividerTargetMessageId ||
      hasMarkedInitialUnreadRef.current ||
      unreadObserverFiredRef.current
    ) {
      return;
    }
    const scroller = scrollRef.current;
    if (!scroller) {
      return;
    }
    const targetEl = scroller.querySelector(
      `[data-testid="message-bubble-${dividerTargetMessageId}"]`,
    );
    if (!targetEl) {
      return;
    }
    const scrollerRect = scroller.getBoundingClientRect();
    const targetRect = targetEl.getBoundingClientRect();
    const hasMeasuredGeometry = scrollerRect.height > 0 && targetRect.height > 0;
    if (
      hasMeasuredGeometry &&
      targetRect.bottom >= scrollerRect.top &&
      targetRect.top <= scrollerRect.bottom
    ) {
      unreadObserverFiredRef.current = true;
      hasMarkedInitialUnreadRef.current = true;
      const targetSeq = highestSeenBottomSeqRef.current ?? lastItem?.seq;
      if (targetSeq !== undefined) {
        emitMarkRead(targetSeq);
      }
    }
  }, [dividerTargetMessageId, emitMarkRead, lastItem]);

  // Observe first unread message entering viewport for >50 unread deferral.
  useEffect(() => {
    if (
      !dividerTargetMessageId ||
      hasMarkedInitialUnreadRef.current ||
      unreadObserverFiredRef.current ||
      !hasLoadedFirstUnread ||
      visitUnreadCountRef.current <= 0
    ) {
      return;
    }
    const scroller = scrollRef.current;
    if (!scroller) {
      return;
    }
    const targetEl = scroller.querySelector(
      `[data-testid="message-bubble-${dividerTargetMessageId}"]`,
    );
    if (!targetEl) {
      return;
    }
    if (typeof IntersectionObserver !== "function") {
      checkFirstUnreadInViewportByRect();
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          unreadObserverFiredRef.current = true;
          hasMarkedInitialUnreadRef.current = true;
          const targetSeq = highestSeenBottomSeqRef.current ?? lastItem?.seq;
          if (targetSeq !== undefined) {
            emitMarkRead(targetSeq);
          }
          observer.disconnect();
        }
      },
      { root: scroller, threshold: 0 },
    );

    observer.observe(targetEl);
    return () => {
      observer.disconnect();
    };
  }, [
    checkFirstUnreadInViewportByRect,
    dividerTargetMessageId,
    emitMarkRead,
    hasLoadedFirstUnread,
    lastItem,
  ]);

  // Scroll highlighted or active search message into view when jumping.
  const scrollTargetMessageId = highlightedMessageId ?? activeSearchMessageId;
  useEffect(() => {
    if (!scrollTargetMessageId) {
      return;
    }
    const scroller = scrollRef.current;
    if (!scroller) {
      return;
    }
    const targetEl = scroller.querySelector(
      `[data-testid="message-bubble-${scrollTargetMessageId}"]`,
    );
    if (targetEl && typeof targetEl.scrollIntoView === "function") {
      targetEl.scrollIntoView({
        behavior: prefersReducedMotion() ? "auto" : "smooth",
        block: "center",
      });
    }
  }, [scrollTargetMessageId, items.length]);

  // Dismiss divider and scroll to bottom when parent signals an own send.
  useEffect(() => {
    if (ownSendSignal === prevOwnSendSignalRef.current) {
      return;
    }
    prevOwnSendSignalRef.current = ownSendSignal;
    setDividerDismissed(true);
    pendingNewCountRef.current = 0;
    setPendingNewCount(0);
    setIsScrolledUp(false);
    const el = scrollRef.current;
    if (el) {
      scrollToBottom(el, "auto");
      prevScrollHeightRef.current = el.scrollHeight;
      prevScrollTopRef.current = el.scrollTop;
    }
    if (lastItem) {
      highestSeenBottomSeqRef.current = Math.max(highestSeenBottomSeqRef.current ?? 0, lastItem.seq);
      emitMarkRead(lastItem.seq);
    }
  }, [emitMarkRead, lastItem, ownSendSignal]);

  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (!el) {
      return;
    }

    if (items.length === 0) {
      didInitialScrollRef.current = false;
      prevFirstItemIdRef.current = null;
      prevLastItemIdRef.current = null;
      prevScrollHeightRef.current = el.scrollHeight;
      prevScrollTopRef.current = el.scrollTop;
      return;
    }

    const prevFirst = prevFirstItemIdRef.current;
    const prevLast = prevLastItemIdRef.current;

    if (!didInitialScrollRef.current) {
      el.scrollTop = el.scrollHeight;
      didInitialScrollRef.current = true;
      setIsScrolledUp(false);
      pendingNewCountRef.current = 0;
      setPendingNewCount(0);
      if (lastItem) {
        highestSeenBottomSeqRef.current = lastItem.seq;
        if (visitUnreadCountRef.current > 0 && hasLoadedFirstUnread) {
          hasMarkedInitialUnreadRef.current = true;
          emitMarkRead(lastItem.seq);
        }
      }
    } else if (prevFirst !== null && firstItemId !== prevFirst) {
      // Older items prepended above previous top item: compensate scroll delta.
      const heightDelta = el.scrollHeight - prevScrollHeightRef.current;
      if (heightDelta > 0) {
        el.scrollTop = prevScrollTopRef.current + heightDelta;
      }
    } else if (prevLast !== null && lastItemId !== prevLast) {
      // New message(s) appended at bottom.
      const prevIdx = items.findIndex((item) => item.id === prevLast);
      const newlyAppended = prevIdx >= 0 ? items.slice(prevIdx + 1) : lastItem ? [lastItem] : [];
      const incomingCount = newlyAppended.filter(
        (item) => item.kind === "user_message" && item.senderId !== currentUserId,
      ).length;

      const distanceFromBottom =
        prevScrollHeightRef.current - prevScrollTopRef.current - el.clientHeight;
      const isOwnLast = lastItem?.kind === "user_message" && lastItem.senderId === currentUserId;

      if (isOwnLast) {
        setDividerDismissed(true);
        pendingNewCountRef.current = 0;
        setPendingNewCount(0);
        setIsScrolledUp(false);
        scrollToBottom(el, "auto");
        if (lastItem) {
          highestSeenBottomSeqRef.current = Math.max(
            highestSeenBottomSeqRef.current ?? 0,
            lastItem.seq,
          );
          hasMarkedInitialUnreadRef.current = true;
          emitMarkRead(lastItem.seq);
        }
      } else if (distanceFromBottom <= BOTTOM_STICK_THRESHOLD_PX) {
        // Near bottom (including hidden/backgrounded tabs): scroll gently and mark read if caught up.
        const behavior: ScrollBehavior = prefersReducedMotion() ? "auto" : "smooth";
        scrollToBottom(el, behavior);
        pendingNewCountRef.current = 0;
        setPendingNewCount(0);
        setIsScrolledUp(false);
        if (lastItem) {
          highestSeenBottomSeqRef.current = Math.max(
            highestSeenBottomSeqRef.current ?? 0,
            lastItem.seq,
          );
          if (!hasUnloadedUnreadAbove) {
            emitMarkRead(lastItem.seq);
          }
        }
      } else {
        // Scrolled upward: preserve scrollTop strictly, do not mark read, increment waiting count.
        setIsScrolledUp(true);
        if (incomingCount > 0) {
          const nextPending = pendingNewCountRef.current + incomingCount;
          pendingNewCountRef.current = nextPending;
          setPendingNewCount(nextPending);
        }
      }
    }

    prevFirstItemIdRef.current = firstItemId;
    prevLastItemIdRef.current = lastItemId;
    prevScrollHeightRef.current = el.scrollHeight;
    prevScrollTopRef.current = el.scrollTop;
  }, [
    currentUserId,
    emitMarkRead,
    firstItemId,
    hasLoadedFirstUnread,
    hasUnloadedUnreadAbove,
    items,
    lastItem,
    lastItemId,
  ]);

  function handleScroll() {
    const el = scrollRef.current;
    if (!el) {
      return;
    }

    prevScrollTopRef.current = el.scrollTop;
    prevScrollHeightRef.current = el.scrollHeight;

    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    const nearBottom = distanceFromBottom <= BOTTOM_STICK_THRESHOLD_PX;
    setIsScrolledUp(!nearBottom);

    if (nearBottom) {
      const hadPending = pendingNewCountRef.current > 0;
      pendingNewCountRef.current = 0;
      setPendingNewCount(0);
      if (lastItem) {
        highestSeenBottomSeqRef.current = Math.max(
          highestSeenBottomSeqRef.current ?? 0,
          lastItem.seq,
        );
        if (!hasUnloadedUnreadAbove) {
          const canAdvance =
            hadPending ||
            unreadObserverFiredRef.current ||
            hasMarkedInitialUnreadRef.current ||
            visitFirstUnreadSeqRef.current === null;
          if (canAdvance) {
            emitMarkRead(lastItem.seq);
          }
        }
      }
    }

    checkFirstUnreadInViewportByRect();

    if (hasMore && !isLoadingOlder && onLoadOlder && el.scrollTop <= TOP_SCROLL_THRESHOLD_PX) {
      onLoadOlder();
    }
  }

  function handleLoadOlderClick() {
    const el = scrollRef.current;
    if (el) {
      prevScrollTopRef.current = el.scrollTop;
      prevScrollHeightRef.current = el.scrollHeight;
    }
    onLoadOlder?.();
  }

  function handleJumpToLatestClick() {
    const el = scrollRef.current;
    if (el) {
      scrollToBottom(el, "auto");
      prevScrollTopRef.current = el.scrollTop;
      prevScrollHeightRef.current = el.scrollHeight;
    }
    pendingNewCountRef.current = 0;
    setPendingNewCount(0);
    setIsScrolledUp(false);
    if (lastItem) {
      highestSeenBottomSeqRef.current = Math.max(
        highestSeenBottomSeqRef.current ?? 0,
        lastItem.seq,
      );
      if (!hasUnloadedUnreadAbove) {
        hasMarkedInitialUnreadRef.current = true;
        emitMarkRead(lastItem.seq);
      }
    }
  }

  if (items.length === 0) {
    return (
      <div
        ref={scrollRef}
        data-testid="message-feed-scroll"
        className="flex min-h-0 flex-1 flex-col items-center justify-center overflow-y-auto px-4 py-8 text-center"
      >
        {emptyPrompt && (
          <p className="max-w-sm text-sm leading-relaxed text-muted-foreground">{emptyPrompt}</p>
        )}
        {typers.length > 0 && (
          <div className="mt-4 flex w-full justify-start">
            <TypingIndicatorBubble conversationType={conversationType} typers={typers} />
          </div>
        )}
      </div>
    );
  }

  const renderedEntries: React.ReactNode[] = [];
  let lastDayKey: string | null = null;

  for (const item of items) {
    const dayKey = getLocalDayKey(item.createdAt);
    if (dayKey !== lastDayKey) {
      lastDayKey = dayKey;
      renderedEntries.push(
        <DaySeparator key={`day-${dayKey}`} label={formatDaySeparatorLabel(item.createdAt, now)} />,
      );
    }

    if (item.id === dividerTargetMessageId) {
      renderedEntries.push(<UnreadDivider key="unread-divider" />);
    }

    if (item.kind === "system_notice") {
      renderedEntries.push(<SystemNotice key={item.id} id={item.id} text={item.text} />);
    } else {
      const isOwn = item.senderId === currentUserId;
      renderedEntries.push(
        <MessageBubble
          key={item.id}
          item={item}
          isOwn={isOwn}
          showSenderName={conversationType === "group" && !isOwn}
          currentUserId={currentUserId}
          canModifyMessages={canModifyMessages}
          canReply={canReply}
          isEditing={editingMessageId === item.id}
          isHighlighted={highlightedMessageId === item.id}
          searchHighlightQuery={searchHighlightQuery}
          isSearchActive={activeSearchMessageId === item.id}
          onReply={onReply}
          onJumpToMessage={onJumpToMessage}
          onStartEdit={onStartEdit}
          onSaveEdit={onSaveEdit}
          onCancelEdit={onCancelEdit}
          onRequestDelete={onRequestDelete}
          onOpenMessageDetails={
            conversationType === "group" && canModifyMessages ? onOpenMessageDetails : undefined
          }
          onMediaRejected={onMediaRejected}
          onActionMenuOpenChange={onActionMenuOpenChange}
        />,
      );
    }
  }

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <div
        ref={scrollRef}
        data-testid="message-feed-scroll"
        onScroll={handleScroll}
        className="flex min-h-0 flex-1 flex-col overflow-y-auto px-3 py-3 sm:px-4"
      >
        {hasMore && (
          <div className="mb-3 flex justify-center">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isLoadingOlder}
              onClick={handleLoadOlderClick}
              className="min-h-11 px-4 text-xs focus-visible:ring-offset-background"
            >
              {isLoadingOlder ? "Loading older messages..." : "Load older messages"}
            </Button>
          </div>
        )}

        <div
          role="log"
          aria-label="Messages"
          aria-live="polite"
          aria-relevant="additions"
          className="flex min-w-0 flex-col gap-2"
        >
          {renderedEntries}
          {!isScrolledUp && typers.length > 0 && (
            <TypingIndicatorBubble conversationType={conversationType} typers={typers} />
          )}
        </div>
      </div>

      {jumpNotice && (
        <div
          role="status"
          aria-live="polite"
          className="pointer-events-none absolute inset-x-0 top-3 z-10 flex justify-center px-3"
        >
          <span className="rounded-md border border-border bg-card px-3 py-1.5 text-xs font-medium text-foreground shadow-card">
            {jumpNotice}
          </span>
        </div>
      )}

      {isScrolledUp && (
        <div className="pointer-events-none absolute inset-x-0 bottom-3 z-10 flex justify-center px-3">
          <div className="pointer-events-auto">
            <JumpToLatestButton
              pendingNewCount={pendingNewCount}
              onClick={handleJumpToLatestClick}
            />
          </div>
        </div>
      )}
    </div>
  );
}
