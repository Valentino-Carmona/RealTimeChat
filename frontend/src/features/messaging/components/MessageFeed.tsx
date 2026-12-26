import { useLayoutEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { DaySeparator } from "@/features/messaging/components/DaySeparator";
import { MessageBubble } from "@/features/messaging/components/MessageBubble";
import { SystemNotice } from "@/features/messaging/components/SystemNotice";
import { formatDaySeparatorLabel, getLocalDayKey } from "@/features/messaging/date-format";
import type { ConversationKind, FeedItem } from "@/features/messaging/types";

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
}: MessageFeedProps) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const didInitialScrollRef = useRef(false);
  const prevFirstItemIdRef = useRef<string | null>(null);
  const prevLastItemIdRef = useRef<string | null>(null);
  const prevScrollHeightRef = useRef<number>(0);
  const prevScrollTopRef = useRef<number>(0);

  const firstItemId = items[0]?.id ?? null;
  const lastItem = items[items.length - 1] ?? null;
  const lastItemId = lastItem?.id ?? null;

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
    } else if (prevFirst !== null && firstItemId !== prevFirst) {
      // Older items prepended above previous top item: compensate scroll delta.
      const heightDelta = el.scrollHeight - prevScrollHeightRef.current;
      if (heightDelta > 0) {
        el.scrollTop = prevScrollTopRef.current + heightDelta;
      }
    } else if (prevLast !== null && lastItemId !== prevLast) {
      // New message appended at bottom.
      const distanceFromBottom =
        prevScrollHeightRef.current - prevScrollTopRef.current - el.clientHeight;
      const isOwnLast = lastItem?.kind === "user_message" && lastItem.senderId === currentUserId;
      if (isOwnLast || distanceFromBottom <= BOTTOM_STICK_THRESHOLD_PX) {
        el.scrollTop = el.scrollHeight;
      }
    }

    prevFirstItemIdRef.current = firstItemId;
    prevLastItemIdRef.current = lastItemId;
    prevScrollHeightRef.current = el.scrollHeight;
    prevScrollTopRef.current = el.scrollTop;
  }, [currentUserId, firstItemId, items.length, lastItem, lastItemId]);

  function handleScroll() {
    const el = scrollRef.current;
    if (!el) {
      return;
    }

    prevScrollTopRef.current = el.scrollTop;
    prevScrollHeightRef.current = el.scrollHeight;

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
        />,
      );
    }
  }

  return (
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
      </div>
    </div>
  );
}
