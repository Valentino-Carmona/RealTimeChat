import { ArrowLeft, EyeOff, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Outlet, useLocation, useNavigate, useParams } from "react-router-dom";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useLogout } from "@/features/accounts/api";
import {
  toConversationSummary,
  useClearConversation,
  useConversationDetail,
  useHideConversation,
  useMarkConversationRead,
  useOpenDm,
} from "@/features/conversations/api";
import { ClearConversationDialog } from "@/features/conversations/components/ClearConversationDialog";
import { CombinedSidebarSearch } from "@/features/conversations/components/CombinedSidebarSearch";
import {
  ConversationActionMenu,
  type ConversationActionMenuItem,
} from "@/features/conversations/components/ConversationActionMenu";
import type { DirectoryUserEntry, SidebarFilter } from "@/features/conversations/types";
import {
  flattenMessagePages,
  useMessagesInfiniteQuery,
  useSendMessage,
} from "@/features/messaging/api";
import { MessageComposer } from "@/features/messaging/components/MessageComposer";
import { MessageFeed } from "@/features/messaging/components/MessageFeed";
import { toUserMessageFeedItem } from "@/features/messaging/types";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import { ConversationPanel } from "@/features/shell/components/ConversationPanel";
import { EmptyStatePanel } from "@/features/shell/components/EmptyStatePanel";
import { ShellSidebar } from "@/features/shell/components/ShellSidebar";
import { type ConversationSummary, useConversations } from "@/features/shell/conversation-data";
import { useViewportMode } from "@/features/shell/use-viewport-mode";
import { ApiError } from "@/lib/api-client";
import { useAuthStore } from "@/lib/auth-store";

export interface ShellLocationState {
  fromList?: boolean;
  unavailableConversation?: boolean;
}

export interface AppShellProps {
  onSignOut?: () => void;
  isSigningOut?: boolean;
  isConversationsLoading?: boolean;
  enableDetailLookup?: boolean;
  activeFilter?: SidebarFilter;
  onFilterChange?: (filter: SidebarFilter) => void;
  hasMoreConversations?: boolean;
  isFetchingNextPage?: boolean;
  onLoadMoreConversations?: () => void;
}

function isTextInputTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }

  const tagName = target.tagName;
  if (tagName === "INPUT" || tagName === "TEXTAREA" || tagName === "SELECT") {
    return true;
  }

  if (target.isContentEditable) {
    return true;
  }

  let current: HTMLElement | null = target;
  while (current) {
    const contentEditable = current.getAttribute("contenteditable");
    if (contentEditable === "false") {
      return false;
    }
    if (
      contentEditable === "" ||
      contentEditable === "true" ||
      contentEditable === "plaintext-only"
    ) {
      return true;
    }
    current = current.parentElement;
  }

  return false;
}

export function AppShell({
  onSignOut,
  isSigningOut = false,
  isConversationsLoading = false,
  enableDetailLookup = false,
  activeFilter,
  onFilterChange,
  hasMoreConversations = false,
  isFetchingNextPage = false,
  onLoadMoreConversations,
}: AppShellProps) {
  const user = useAuthStore((state) => state.user);
  const logout = useLogout();
  const openDm = useOpenDm();
  const hideConversation = useHideConversation();
  const clearConversation = useClearConversation();
  const markConversationRead = useMarkConversationRead();
  const viewportMode = useViewportMode();
  const conversations = useConversations();
  const { conversationId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  const [showUnavailableNotice, setShowUnavailableNotice] = useState(false);
  const [showMediaRejectedNotice, setShowMediaRejectedNotice] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [isDirectorySearchActive, setIsDirectorySearchActive] = useState(false);
  const [ownSendSignal, setOwnSendSignal] = useState(0);
  const [clearDialogConversation, setClearDialogConversation] =
    useState<ConversationSummary | null>(null);
  const [isActionMenuOpen, setIsActionMenuOpen] = useState(false);
  const [isSidebarMenuOpen, setIsSidebarMenuOpen] = useState(false);
  const [internalFilter, setInternalFilter] = useState<SidebarFilter>("all");
  const headerMenuTriggerRef = useRef<HTMLButtonElement | null>(null);
  const directLinkUnhiddenRef = useRef<string | null>(null);
  const pendingFocusListRef = useRef(false);
  const isOverlayOpen =
    clearDialogConversation !== null || isActionMenuOpen || isSidebarMenuOpen;
  const isControlledFilter = onFilterChange !== undefined;
  const effectiveFilter = isControlledFilter ? (activeFilter ?? "all") : internalFilter;
  const handleFilterChange = onFilterChange ?? setInternalFilter;

  const visibleConversations = useMemo(() => {
    if (isControlledFilter || effectiveFilter === "all") {
      return conversations;
    }
    if (effectiveFilter === "dm") {
      return conversations.filter((conversation) => conversation.type !== "group");
    }
    if (effectiveFilter === "groups") {
      return conversations.filter((conversation) => conversation.type === "group");
    }
    return conversations.filter((conversation) => (conversation.unreadCount ?? 0) > 0);
  }, [conversations, effectiveFilter, isControlledFilter]);
  const handledNoticeKeyRef = useRef<string | null>(null);
  const pendingRestoreConversationIdRef = useRef<string | null>(null);
  const titleHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const listContainerRef = useRef<HTMLElement | null>(null);
  const itemRefs = useRef<Map<string, HTMLButtonElement | null>>(new Map());

  const locationState = (location.state as ShellLocationState | null) ?? null;
  const fromList = locationState?.fromList === true;
  const hasUnavailableFlag = locationState?.unavailableConversation === true;

  const listConversation = conversationId
    ? (conversations.find((conversation) => conversation.id === conversationId) ?? null)
    : null;

  const shouldLookupDetail =
    enableDetailLookup &&
    Boolean(user) &&
    Boolean(conversationId) &&
    listConversation === null &&
    !isConversationsLoading;

  const detailQuery = useConversationDetail(conversationId ?? null, {
    enabled: shouldLookupDetail,
  });

  const detailConversation =
    shouldLookupDetail && detailQuery.data && detailQuery.data.id === conversationId
      ? toConversationSummary(detailQuery.data)
      : null;

  const activeConversation = listConversation ?? detailConversation;
  const activeConversationId = activeConversation?.id ?? null;
  const clearGeneration = useRealtimeControlStore((state) =>
    activeConversationId ? (state.clearGenerationById[activeConversationId] ?? 0) : 0,
  );

  const messagesQuery = useMessagesInfiniteQuery(activeConversationId, {
    enabled: Boolean(user) && activeConversationId !== null,
  });
  const sendMessage = useSendMessage(activeConversationId ?? "");

  const feedItems = flattenMessagePages(messagesQuery.data).map(toUserMessageFeedItem);

  const handleSendMessage = useCallback(
    async (body: string) => {
      if (!activeConversationId) {
        return;
      }
      await sendMessage.mutateAsync(body);
      setOwnSendSignal((prev) => prev + 1);
    },
    [activeConversationId, sendMessage],
  );

  const handleMarkRead = useCallback(
    (lastReadSeq: number) => {
      if (!activeConversationId) {
        return;
      }
      markConversationRead.mutate({
        conversationId: activeConversationId,
        lastReadSeq,
      });
    },
    [activeConversationId, markConversationRead],
  );

  const handleLoadOlderMessages = useCallback(() => {
    if (messagesQuery.hasNextPage && !messagesQuery.isFetchingNextPage) {
      void messagesQuery.fetchNextPage();
    }
  }, [messagesQuery]);

  const isResolvingConversation =
    Boolean(user) &&
    Boolean(conversationId) &&
    activeConversation === null &&
    (isConversationsLoading || (shouldLookupDetail && detailQuery.isLoading));

  const handleRegisterItemRef = useCallback(
    (id: string, element: HTMLButtonElement | null) => {
      if (element) {
        itemRefs.current.set(id, element);
      } else {
        itemRefs.current.delete(id);
      }
    },
    [],
  );

  const handleSignOut = onSignOut ?? (() => logout.mutate());
  const signingOut = isSigningOut || logout.isPending;

  const handleSelectConversation = useCallback(
    (nextConversationId: string) => {
      if (activeConversationId === nextConversationId) {
        return;
      }

      setShowUnavailableNotice(false);
      setActionError(null);
      const encodedId = encodeURIComponent(nextConversationId);

      if (activeConversationId === null) {
        navigate(`/conversations/${encodedId}`, {
          state: { fromList: true } satisfies ShellLocationState,
        });
      } else {
        navigate(`/conversations/${encodedId}`, {
          replace: true,
          state: { fromList } satisfies ShellLocationState,
        });
      }
    },
    [activeConversationId, fromList, navigate],
  );

  const handleSelectDirectoryUser = useCallback(
    async (selectedUser: DirectoryUserEntry) => {
      setShowUnavailableNotice(false);
      setActionError(null);
      try {
        const result = await openDm.mutateAsync(selectedUser.id);
        handleSelectConversation(result.conversation.id);
      } catch (error) {
        const message =
          error instanceof ApiError
            ? error.message
            : "Could not open this conversation. Please try again.";
        setActionError(message);
      }
    },
    [handleSelectConversation, openDm],
  );

  const handleBackToList = useCallback(() => {
    if (activeConversationId === null) {
      return;
    }

    if (viewportMode === "mobile") {
      pendingRestoreConversationIdRef.current = activeConversationId;
    } else {
      pendingRestoreConversationIdRef.current = null;
    }

    if (fromList) {
      navigate(-1);
    } else {
      navigate("/", { replace: true });
    }
  }, [activeConversationId, fromList, navigate, viewportMode]);

  useEffect(() => {
    if (viewportMode === "desktop" && activeConversationId === null) {
      pendingRestoreConversationIdRef.current = null;
    }
  }, [activeConversationId, viewportMode]);

  useEffect(() => {
    if (viewportMode === "mobile" && activeConversationId !== null) {
      titleHeadingRef.current?.focus();
    }
  }, [activeConversationId, viewportMode]);

  const closeActiveConversationCleanly = useCallback(
    (hiddenConversationId: string) => {
      if (directLinkUnhiddenRef.current === hiddenConversationId) {
        directLinkUnhiddenRef.current = null;
      }
      if (
        activeConversationId !== hiddenConversationId &&
        conversationId !== hiddenConversationId
      ) {
        return;
      }
      setClearDialogConversation((current) =>
        current?.id === hiddenConversationId ? null : current,
      );
      setShowUnavailableNotice(false);
      pendingRestoreConversationIdRef.current = null;
      if (viewportMode === "mobile") {
        pendingFocusListRef.current = true;
      }
      navigate("/", { replace: true, state: null });
    },
    [activeConversationId, conversationId, navigate, viewportMode],
  );

  useEffect(() => {
    useRealtimeControlStore.getState().registerHiddenHandler(closeActiveConversationCleanly);
    return () => {
      useRealtimeControlStore.getState().registerHiddenHandler(null);
    };
  }, [closeActiveConversationCleanly]);

  useEffect(() => {
    if (
      directLinkUnhiddenRef.current !== null &&
      conversationId !== directLinkUnhiddenRef.current
    ) {
      directLinkUnhiddenRef.current = null;
    }
  }, [conversationId]);

  useEffect(() => {
    if (
      !user ||
      !conversationId ||
      !shouldLookupDetail ||
      !detailQuery.data ||
      detailQuery.data.id !== conversationId ||
      detailQuery.data.is_hidden !== true ||
      directLinkUnhiddenRef.current === conversationId
    ) {
      return;
    }
    directLinkUnhiddenRef.current = conversationId;
    openDm.mutate(detailQuery.data.partner.id);
  }, [conversationId, detailQuery.data, openDm, shouldLookupDetail, user]);

  useEffect(() => {
    if (viewportMode !== "mobile" || activeConversationId !== null || isResolvingConversation) {
      return;
    }

    if (pendingFocusListRef.current) {
      if (listContainerRef.current) {
        pendingFocusListRef.current = false;
        pendingRestoreConversationIdRef.current = null;
        listContainerRef.current.focus();
      }
      return;
    }

    const restoreId = pendingRestoreConversationIdRef.current;
    if (!restoreId) {
      return;
    }

    pendingRestoreConversationIdRef.current = null;
    const targetButton = itemRefs.current.get(restoreId);
    if (targetButton) {
      targetButton.focus();
    } else {
      listContainerRef.current?.focus();
    }
  }, [activeConversationId, isResolvingConversation, viewportMode]);

  useEffect(() => {
    if (!user || !conversationId || activeConversation !== null || isConversationsLoading) {
      return;
    }

    if (shouldLookupDetail && !detailQuery.isError) {
      return;
    }

    setShowUnavailableNotice(true);
    navigate("/", { replace: true, state: null });
  }, [
    activeConversation,
    conversationId,
    detailQuery.isError,
    isConversationsLoading,
    navigate,
    shouldLookupDetail,
    user,
  ]);

  useEffect(() => {
    if (!hasUnavailableFlag) {
      handledNoticeKeyRef.current = null;
      return;
    }

    if (location.pathname !== "/" || handledNoticeKeyRef.current === location.key) {
      return;
    }

    handledNoticeKeyRef.current = location.key;
    setShowUnavailableNotice(true);
    navigate("/", { replace: true, state: null });
  }, [hasUnavailableFlag, location.key, location.pathname, navigate]);

  useEffect(() => {
    if (activeConversationId === null) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.isComposing || isOverlayOpen) {
        return;
      }

      if (isTextInputTarget(event.target)) {
        return;
      }

      event.preventDefault();
      handleBackToList();
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [activeConversationId, handleBackToList, isOverlayOpen]);

  const handleHideConversation = useCallback(
    async (targetId: string) => {
      setActionError(null);
      if (directLinkUnhiddenRef.current === targetId) {
        directLinkUnhiddenRef.current = null;
      }
      try {
        await hideConversation.mutateAsync(targetId);
      } catch (error) {
        const message =
          error instanceof ApiError && error.code === "rate_limited"
            ? error.message
            : "Could not hide this chat. Please check your connection and try again.";
        setActionError(message);
      }
    },
    [hideConversation],
  );

  const handleOpenClearDialog = useCallback((conversation: ConversationSummary) => {
    setActionError(null);
    setClearDialogConversation(conversation);
  }, []);

  const handleCancelClearDialog = useCallback(() => {
    if (!clearConversation.isPending) {
      setClearDialogConversation(null);
    }
  }, [clearConversation.isPending]);

  const handleConfirmClearDialog = useCallback(async () => {
    if (!clearDialogConversation) {
      return;
    }
    const targetId = clearDialogConversation.id;
    setActionError(null);
    try {
      await clearConversation.mutateAsync(targetId);
      setClearDialogConversation(null);
    } catch (error) {
      setClearDialogConversation(null);
      const message =
        error instanceof ApiError && error.code === "rate_limited"
          ? error.message
          : "Could not clear this chat. Please check your connection and try again.";
      setActionError(message);
    }
  }, [clearConversation, clearDialogConversation]);

  const handleMediaRejected = useCallback(() => {
    setShowMediaRejectedNotice(true);
  }, []);

  const handleDismissMediaRejected = useCallback(() => {
    setShowMediaRejectedNotice(false);
  }, []);

  useEffect(() => {
    setShowMediaRejectedNotice(false);
  }, [activeConversationId]);

  const activeHeaderMenuItems = useMemo<ConversationActionMenuItem[]>(() => {
    if (!activeConversation || activeConversation.type === "group") {
      return [];
    }
    return [
      {
        id: "hide-chat",
        label: "Hide chat",
        icon: EyeOff,
        disabled: hideConversation.isPending || clearConversation.isPending,
        onSelect: () => {
          void handleHideConversation(activeConversation.id);
        },
      },
      {
        id: "clear-chat",
        label: "Clear chat",
        icon: Trash2,
        destructive: true,
        disabled: hideConversation.isPending || clearConversation.isPending,
        onSelect: () => handleOpenClearDialog(activeConversation),
      },
    ];
  }, [
    activeConversation,
    clearConversation.isPending,
    handleHideConversation,
    handleOpenClearDialog,
    hideConversation.isPending,
  ]);

  if (!user) {
    return null;
  }

  const unavailableNotice = showUnavailableNotice ? (
    <div className="shrink-0 px-3 pt-3 md:px-4 md:pt-4">
      <Alert
        variant="info"
        role="status"
        aria-live="polite"
        className="flex items-center justify-between gap-2 py-2"
      >
        <span className="min-w-0 flex-1">That conversation is not available.</span>
        <Button
          variant="ghost"
          size="icon"
          type="button"
          aria-label="Dismiss notice"
          onClick={() => setShowUnavailableNotice(false)}
          className="shrink-0 text-info-text hover:bg-info-border/15 hover:text-info-text focus-visible:ring-offset-info-surface"
        >
          <X aria-hidden="true" className="h-4 w-4" />
        </Button>
      </Alert>
    </div>
  ) : null;

  const actionErrorNotice = actionError ? (
    <div className="shrink-0 px-3 pt-3 md:px-4 md:pt-4">
      <Alert
        variant="destructive"
        role="alert"
        className="flex items-center justify-between gap-2 py-2"
      >
        <span className="min-w-0 flex-1">{actionError}</span>
        <Button
          variant="ghost"
          size="icon"
          type="button"
          aria-label="Dismiss error"
          onClick={() => setActionError(null)}
          className="shrink-0 focus-visible:ring-offset-destructive-surface"
        >
          <X aria-hidden="true" className="h-4 w-4" />
        </Button>
      </Alert>
    </div>
  ) : null;

  const sidebarNotice = (
    <>
      {unavailableNotice}
      {actionErrorNotice}
    </>
  );

  const directorySearchElement = (
    <CombinedSidebarSearch
      onSelectConversation={handleSelectConversation}
      onSelectUser={handleSelectDirectoryUser}
      onActiveChange={setIsDirectorySearchActive}
      disabled={openDm.isPending}
    />
  );

  const loadingConversationPanel = (
    <main
      aria-label="Conversation"
      className="flex h-full min-w-0 flex-1 flex-col items-center justify-center bg-background px-6 text-foreground"
    >
      <p role="status" className="text-sm text-muted-foreground">
        Loading conversation...
      </p>
    </main>
  );

  const isDesktop = viewportMode === "desktop";
  const mobileBackButton = (
    <Button
      variant="ghost"
      size="icon"
      type="button"
      aria-label="Back"
      onClick={handleBackToList}
      className="min-h-11 min-w-11 shrink-0 focus-visible:ring-offset-card"
    >
      <ArrowLeft aria-hidden="true" className="h-5 w-5" />
    </Button>
  );

  const activeHeaderActionsMenu =
    activeConversation && activeHeaderMenuItems.length > 0 ? (
      <ConversationActionMenu
        triggerLabel="Conversation options"
        items={activeHeaderMenuItems}
        disabled={clearConversation.isPending}
        triggerRef={headerMenuTriggerRef}
        onOpenChange={setIsActionMenuOpen}
      />
    ) : null;

  const activeFeedElement = activeConversation ? (
    messagesQuery.isLoading ? (
      <div className="flex min-h-0 flex-1 items-center justify-center px-4 py-8">
        <p role="status" className="text-sm text-muted-foreground">
          Loading messages...
        </p>
      </div>
    ) : (
      <MessageFeed
        key={`${activeConversation.id}:${clearGeneration}`}
        conversationType={activeConversation.type ?? "dm"}
        currentUserId={user.id}
        items={feedItems}
        hasMore={Boolean(messagesQuery.hasNextPage)}
        isLoadingOlder={messagesQuery.isFetchingNextPage}
        onLoadOlder={handleLoadOlderMessages}
        emptyPrompt="No messages yet. Say hello to start the conversation."
        initialFirstUnreadSeq={
          clearGeneration > 0 ? null : (activeConversation.firstUnreadSeq ?? null)
        }
        initialUnreadCount={clearGeneration > 0 ? 0 : (activeConversation.unreadCount ?? 0)}
        ownSendSignal={ownSendSignal}
        onMarkRead={handleMarkRead}
      />
    )
  ) : null;

  const activeComposerElement = activeConversation ? (
    <MessageComposer
      conversationId={activeConversation.id}
      onSend={handleSendMessage}
      onMediaRejected={handleMediaRejected}
    />
  ) : null;

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-background text-foreground">
      {isDesktop ? (
        <>
          <ShellSidebar
            user={user}
            conversations={visibleConversations}
            activeConversationId={activeConversation?.id ?? null}
            viewportMode={viewportMode}
            isSigningOut={signingOut}
            onSelectConversation={handleSelectConversation}
            onSignOut={handleSignOut}
            notice={actionErrorNotice}
            directorySearch={directorySearchElement}
            isDirectorySearchActive={isDirectorySearchActive}
            activeFilter={effectiveFilter}
            onFilterChange={handleFilterChange}
            hasMoreConversations={hasMoreConversations}
            isFetchingNextPage={isFetchingNextPage}
            onLoadMoreConversations={onLoadMoreConversations}
            onHideConversation={(id) => {
              void handleHideConversation(id);
            }}
            isHidingConversation={hideConversation.isPending}
            onMenuOpenChange={setIsSidebarMenuOpen}
          />

          {activeConversation ? (
            <ConversationPanel
              conversation={activeConversation}
              actionsMenu={activeHeaderActionsMenu}
              errorNotice={actionErrorNotice}
              feed={activeFeedElement}
              composer={activeComposerElement}
              showMediaRejectedNotice={showMediaRejectedNotice}
              onMediaRejected={handleMediaRejected}
              onDismissMediaRejected={handleDismissMediaRejected}
            />
          ) : isResolvingConversation ? (
            loadingConversationPanel
          ) : (
            <main
              aria-label="Conversation"
              className="flex h-full min-w-0 flex-1 flex-col bg-background text-foreground"
            >
              {unavailableNotice}
              <EmptyStatePanel
                variant={conversations.length === 0 ? "desktop-zero" : "desktop-unselected"}
              />
            </main>
          )}
        </>
      ) : activeConversation ? (
        <ConversationPanel
          conversation={activeConversation}
          titleHeadingRef={titleHeadingRef}
          backButton={mobileBackButton}
          actionsMenu={activeHeaderActionsMenu}
          errorNotice={actionErrorNotice}
          feed={activeFeedElement}
          composer={activeComposerElement}
          showMediaRejectedNotice={showMediaRejectedNotice}
          onMediaRejected={handleMediaRejected}
          onDismissMediaRejected={handleDismissMediaRejected}
        />
      ) : isResolvingConversation ? (
        loadingConversationPanel
      ) : (
        <ShellSidebar
          user={user}
          conversations={visibleConversations}
          activeConversationId={null}
          viewportMode={viewportMode}
          isSigningOut={signingOut}
          onSelectConversation={handleSelectConversation}
          onSignOut={handleSignOut}
          onRegisterItemRef={handleRegisterItemRef}
          listContainerRef={listContainerRef}
          notice={sidebarNotice}
          directorySearch={directorySearchElement}
          isDirectorySearchActive={isDirectorySearchActive}
          activeFilter={effectiveFilter}
          onFilterChange={handleFilterChange}
          hasMoreConversations={hasMoreConversations}
          isFetchingNextPage={isFetchingNextPage}
          onLoadMoreConversations={onLoadMoreConversations}
          onHideConversation={(id) => {
            void handleHideConversation(id);
          }}
          isHidingConversation={hideConversation.isPending}
          onMenuOpenChange={setIsSidebarMenuOpen}
        />
      )}

      <ClearConversationDialog
        open={clearDialogConversation !== null}
        isPending={clearConversation.isPending}
        restoreFocusRef={headerMenuTriggerRef}
        onCancel={handleCancelClearDialog}
        onConfirm={() => {
          void handleConfirmClearDialog();
        }}
      />

      <Outlet />
    </div>
  );
}
