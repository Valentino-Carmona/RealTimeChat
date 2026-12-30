import { ArrowLeft, Ban, EyeOff, Search, Trash2, User, UserCheck, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Outlet, useLocation, useNavigate, useParams } from "react-router-dom";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useLogout } from "@/features/accounts/api";
import { useBlockUser, useUnblockUser } from "@/features/blocking/api";
import { BlockedComposerNotice } from "@/features/blocking/components/BlockedComposerNotice";
import { BlockUserDialog } from "@/features/blocking/components/BlockUserDialog";
import { PartnerProfilePopover } from "@/features/blocking/components/PartnerProfilePopover";
import {
  toConversationSummary,
  useClearConversation,
  useConversationDetail,
  useHideConversation,
  useMarkConversationRead,
  useOpenDm,
  useRemoveDepartedGroupFromSidebar,
} from "@/features/conversations/api";
import { ClearConversationDialog } from "@/features/conversations/components/ClearConversationDialog";
import { CombinedSidebarSearch } from "@/features/conversations/components/CombinedSidebarSearch";
import {
  ConversationActionMenu,
  type ConversationActionMenuItem,
} from "@/features/conversations/components/ConversationActionMenu";
import { CreateGroupModal } from "@/features/conversations/components/CreateGroupModal";
import { DepartedGroupComposerNotice } from "@/features/conversations/components/DepartedGroupComposerNotice";
import { GroupConfirmDialog } from "@/features/conversations/components/GroupConfirmDialog";
import { GroupDetailsDrawer } from "@/features/conversations/components/GroupDetailsDrawer";
import type { DirectoryUserEntry, SidebarFilter } from "@/features/conversations/types";
import {
  flattenMessagePages,
  useDeleteMessage,
  useEditMessage,
  useMessageSearchQuery,
  useMessagesInfiniteQuery,
  useSendMessage,
} from "@/features/messaging/api";
import { ConversationSearchBar } from "@/features/messaging/components/ConversationSearchBar";
import { DeleteMessageDialog } from "@/features/messaging/components/DeleteMessageDialog";
import { MessageComposer } from "@/features/messaging/components/MessageComposer";
import { MessageDetailsDrawer } from "@/features/messaging/components/MessageDetailsDrawer";
import { MessageFeed } from "@/features/messaging/components/MessageFeed";
import { formatTypingLabel } from "@/features/messaging/date-format";
import { useDraftStore } from "@/features/messaging/draft-store";
import { toFeedItem, type UserMessageFeedItem } from "@/features/messaging/types";
import { useRealtimeControlStore } from "@/features/realtime/control-store";
import { usePresenceTypingStore } from "@/features/realtime/presence-typing-store";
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
  const blockUser = useBlockUser();
  const unblockUser = useUnblockUser();
  const hideConversation = useHideConversation();
  const removeDepartedGroup = useRemoveDepartedGroupFromSidebar();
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
  const [removeFromSidebarTarget, setRemoveFromSidebarTarget] =
    useState<ConversationSummary | null>(null);
  const [blockDialogTarget, setBlockDialogTarget] = useState<{
    userId: string;
    displayName: string;
    conversationId: string;
  } | null>(null);
  const [isProfilePopoverOpen, setIsProfilePopoverOpen] = useState(false);
  const [isGroupDetailsOpen, setIsGroupDetailsOpen] = useState(false);
  const [messageDetailsMessageId, setMessageDetailsMessageId] = useState<string | null>(null);
  const [messageDetailsSnapshot, setMessageDetailsSnapshot] =
    useState<UserMessageFeedItem | null>(null);
  const [isMessageDetailsDeleted, setIsMessageDetailsDeleted] = useState(false);
  const [isActionMenuOpen, setIsActionMenuOpen] = useState(false);
  const [isSidebarMenuOpen, setIsSidebarMenuOpen] = useState(false);
  const [isCreateGroupOpen, setIsCreateGroupOpen] = useState(false);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [deleteDialogMessageId, setDeleteDialogMessageId] = useState<string | null>(null);
  const [deleteDialogError, setDeleteDialogError] = useState<string | null>(null);
  const [isMessageMenuOpen, setIsMessageMenuOpen] = useState(false);
  const [highlightedMessageId, setHighlightedMessageId] = useState<string | null>(null);
  const [jumpNotice, setJumpNotice] = useState<string | null>(null);
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [searchRawQuery, setSearchRawQuery] = useState("");
  const [searchDebouncedQuery, setSearchDebouncedQuery] = useState("");
  const [activeSearchIndex, setActiveSearchIndex] = useState(0);
  const highlightTimerRef = useRef<number | null>(null);
  const jumpNoticeTimerRef = useRef<number | null>(null);
  const loadingSearchMessageIdRef = useRef<string | null>(null);
  const [internalFilter, setInternalFilter] = useState<SidebarFilter>("all");
  const headerMenuTriggerRef = useRef<HTMLButtonElement | null>(null);
  const createGroupButtonRef = useRef<HTMLButtonElement | null>(null);
  const searchToggleRef = useRef<HTMLButtonElement | null>(null);
  const identityTriggerRef = useRef<HTMLButtonElement | null>(null);
  const deleteTriggerRef = useRef<HTMLElement | null>(null);
  const messageDetailsTriggerRef = useRef<HTMLElement | null>(null);
  const directLinkUnhiddenRef = useRef<string | null>(null);
  const closingConversationIdRef = useRef<string | null>(null);
  const pendingFocusListRef = useRef(false);
  const isOverlayOpen =
    clearDialogConversation !== null ||
    removeFromSidebarTarget !== null ||
    blockDialogTarget !== null ||
    isProfilePopoverOpen ||
    isGroupDetailsOpen ||
    messageDetailsMessageId !== null ||
    isActionMenuOpen ||
    isSidebarMenuOpen ||
    isCreateGroupOpen ||
    isMessageMenuOpen ||
    editingMessageId !== null ||
    deleteDialogMessageId !== null ||
    isSearchOpen;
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
  const activePartnerId =
    activeConversation && activeConversation.type !== "group"
      ? (activeConversation.partnerId ?? null)
      : null;
  const livePartnerPresence = usePresenceTypingStore((state) =>
    activePartnerId && activePartnerId in state.presenceByUserId
      ? state.presenceByUserId[activePartnerId]
      : undefined,
  );
  const rawActiveTypers = usePresenceTypingStore((state) =>
    activeConversationId ? state.typingByConversationId[activeConversationId] : undefined,
  );
  const resolvedActiveConversation = useMemo(() => {
    if (!activeConversation || activeConversation.type === "group") {
      return activeConversation;
    }
    if (livePartnerPresence === undefined) {
      return activeConversation;
    }
    return {
      ...activeConversation,
      partnerPresence: livePartnerPresence,
    };
  }, [activeConversation, livePartnerPresence]);
  const clearGeneration = useRealtimeControlStore((state) =>
    activeConversationId ? (state.clearGenerationById[activeConversationId] ?? 0) : 0,
  );

  const messagesQuery = useMessagesInfiniteQuery(activeConversationId, {
    enabled: Boolean(user) && activeConversationId !== null,
  });
  const sendMessage = useSendMessage(activeConversationId ?? "");
  const editMessage = useEditMessage(activeConversationId ?? "");
  const deleteMessage = useDeleteMessage(activeConversationId ?? "");
  const messageSearchQuery = useMessageSearchQuery(activeConversationId, searchDebouncedQuery, {
    enabled: Boolean(user) && activeConversationId !== null && isSearchOpen,
  });

  useEffect(() => {
    setEditingMessageId(null);
    setDeleteDialogMessageId(null);
    setDeleteDialogError(null);
    setMessageDetailsMessageId(null);
    setMessageDetailsSnapshot(null);
    setIsMessageDetailsDeleted(false);
    setIsMessageMenuOpen(false);
    setHighlightedMessageId(null);
    setJumpNotice(null);
    setIsSearchOpen(false);
    setSearchRawQuery("");
    setSearchDebouncedQuery("");
    setActiveSearchIndex(0);
    if (highlightTimerRef.current !== null) {
      window.clearTimeout(highlightTimerRef.current);
      highlightTimerRef.current = null;
    }
    if (jumpNoticeTimerRef.current !== null) {
      window.clearTimeout(jumpNoticeTimerRef.current);
      jumpNoticeTimerRef.current = null;
    }
    loadingSearchMessageIdRef.current = null;
  }, [activeConversationId]);

  useEffect(() => {
    return () => {
      if (highlightTimerRef.current !== null) {
        window.clearTimeout(highlightTimerRef.current);
      }
      if (jumpNoticeTimerRef.current !== null) {
        window.clearTimeout(jumpNoticeTimerRef.current);
      }
    };
  }, []);

  const feedItems = flattenMessagePages(messagesQuery.data).map(toFeedItem);

  const handleSendMessage = useCallback(
    async (body: string, quotedMessageId?: string | null) => {
      if (!activeConversationId) {
        return;
      }
      await sendMessage.mutateAsync({ body, quotedMessageId });
      setOwnSendSignal((prev) => prev + 1);
    },
    [activeConversationId, sendMessage],
  );

  const triggerMessageHighlight = useCallback((messageId: string) => {
    if (highlightTimerRef.current !== null) {
      window.clearTimeout(highlightTimerRef.current);
    }
    setHighlightedMessageId(messageId);
    highlightTimerRef.current = window.setTimeout(() => {
      setHighlightedMessageId(null);
      highlightTimerRef.current = null;
    }, 2000);
  }, []);

  const showTemporaryJumpNotice = useCallback((message: string) => {
    if (jumpNoticeTimerRef.current !== null) {
      window.clearTimeout(jumpNoticeTimerRef.current);
    }
    setJumpNotice(message);
    jumpNoticeTimerRef.current = window.setTimeout(() => {
      setJumpNotice(null);
      jumpNoticeTimerRef.current = null;
    }, 3000);
  }, []);

  const handleReplyToMessage = useCallback(
    (item: UserMessageFeedItem) => {
      if (!activeConversationId || item.isDeleted) {
        return;
      }
      const collapsed = item.body.replace(/\r\n|\r|\n/g, " ");
      const snippet = collapsed.length > 200 ? `${collapsed.slice(0, 200)}…` : collapsed;
      useDraftStore.getState().setReplyTarget(activeConversationId, {
        messageId: item.id,
        seq: item.seq,
        senderId: item.senderId,
        senderDisplayName: item.senderDisplayName,
        bodySnippet: snippet,
      });
    },
    [activeConversationId],
  );

  const ensureMessageLoaded = useCallback(
    async (targetMessageId: string): Promise<boolean> => {
      if (feedItems.some((item) => item.id === targetMessageId)) {
        return true;
      }

      let hasMore = Boolean(messagesQuery.hasNextPage);
      let attempts = 0;
      const maxAttempts = 50;
      while (hasMore && attempts < maxAttempts) {
        attempts += 1;
        const result = await messagesQuery.fetchNextPage();
        const found = result.data?.pages.some((page) =>
          page.items.some((item) => item.id === targetMessageId),
        );
        if (found) {
          return true;
        }
        hasMore = Boolean(result.hasNextPage);
      }

      return false;
    },
    [feedItems, messagesQuery],
  );

  const handleJumpToMessage = useCallback(
    async (targetMessageId: string) => {
      const found = await ensureMessageLoaded(targetMessageId);
      if (found) {
        triggerMessageHighlight(targetMessageId);
      } else {
        showTemporaryJumpNotice("Original message unavailable");
      }
    },
    [ensureMessageLoaded, showTemporaryJumpNotice, triggerMessageHighlight],
  );

  const searchMatches = messageSearchQuery.data?.matches ?? [];
  const searchTotalMatches = messageSearchQuery.data?.total_matches ?? 0;
  const boundedSearchIndex =
    searchMatches.length > 0 ? Math.min(activeSearchIndex, searchMatches.length - 1) : 0;
  const activeSearchMessageId =
    isSearchOpen && searchDebouncedQuery.length > 0 && searchMatches.length > 0
      ? (searchMatches[boundedSearchIndex]?.id ?? null)
      : null;

  useEffect(() => {
    setActiveSearchIndex(0);
  }, [searchDebouncedQuery, activeConversationId]);

  useEffect(() => {
    if (!activeSearchMessageId) {
      loadingSearchMessageIdRef.current = null;
      return;
    }
    if (feedItems.some((item) => item.id === activeSearchMessageId)) {
      loadingSearchMessageIdRef.current = null;
      return;
    }
    if (loadingSearchMessageIdRef.current === activeSearchMessageId) {
      return;
    }
    loadingSearchMessageIdRef.current = activeSearchMessageId;
    void ensureMessageLoaded(activeSearchMessageId).finally(() => {
      if (loadingSearchMessageIdRef.current === activeSearchMessageId) {
        loadingSearchMessageIdRef.current = null;
      }
    });
  }, [activeSearchMessageId, ensureMessageLoaded, feedItems]);

  const handleToggleSearch = useCallback(() => {
    setIsSearchOpen((prev) => {
      if (prev) {
        setSearchRawQuery("");
        setSearchDebouncedQuery("");
        setActiveSearchIndex(0);
        return false;
      }
      return true;
    });
  }, []);

  const handleCloseSearch = useCallback(() => {
    setIsSearchOpen(false);
    setSearchRawQuery("");
    setSearchDebouncedQuery("");
    setActiveSearchIndex(0);
  }, []);

  const handleSearchQueryChange = useCallback((nextRaw: string) => {
    setSearchRawQuery(nextRaw);
    if (nextRaw.trim().length === 0) {
      setSearchDebouncedQuery("");
      setActiveSearchIndex(0);
    }
  }, []);

  const handleNextSearchMatch = useCallback(() => {
    if (searchMatches.length <= 1) {
      return;
    }
    const nextIndex = (boundedSearchIndex + 1) % searchMatches.length;
    setActiveSearchIndex(nextIndex);
  }, [boundedSearchIndex, searchMatches.length]);

  const handlePreviousSearchMatch = useCallback(() => {
    if (searchMatches.length <= 1) {
      return;
    }
    const prevIndex = (boundedSearchIndex - 1 + searchMatches.length) % searchMatches.length;
    setActiveSearchIndex(prevIndex);
  }, [boundedSearchIndex, searchMatches.length]);

  const searchErrorMessage = messageSearchQuery.isError
    ? messageSearchQuery.error instanceof ApiError
      ? messageSearchQuery.error.message
      : "Search could not be completed. Please try again."
    : null;

  const handleStartEditMessage = useCallback((messageId: string) => {
    setEditingMessageId(messageId);
  }, []);

  const handleCancelEditMessage = useCallback(() => {
    setEditingMessageId(null);
  }, []);

  const handleSaveEditMessage = useCallback(
    async (messageId: string, body: string) => {
      if (!activeConversationId) {
        return;
      }
      await editMessage.mutateAsync({ messageId, body });
      setEditingMessageId(null);
    },
    [activeConversationId, editMessage],
  );

  const handleRequestDeleteMessage = useCallback(
    (messageId: string, triggerEl: HTMLElement | null) => {
      deleteTriggerRef.current = triggerEl;
      setDeleteDialogError(null);
      setDeleteDialogMessageId(messageId);
    },
    [],
  );

  const handleOpenMessageDetails = useCallback(
    (item: UserMessageFeedItem, triggerEl: HTMLElement | null) => {
      messageDetailsTriggerRef.current = triggerEl;
      setIsMessageDetailsDeleted(Boolean(item.isDeleted));
      setMessageDetailsSnapshot(item);
      setMessageDetailsMessageId(item.id);
    },
    [],
  );

  const handleCloseMessageDetails = useCallback(() => {
    setMessageDetailsMessageId(null);
    setMessageDetailsSnapshot(null);
    setIsMessageDetailsDeleted(false);
  }, []);

  const handleCancelDeleteMessage = useCallback(() => {
    if (!deleteMessage.isPending) {
      setDeleteDialogMessageId(null);
      setDeleteDialogError(null);
    }
  }, [deleteMessage.isPending]);

  const handleConfirmDeleteMessage = useCallback(async () => {
    if (!activeConversationId || !deleteDialogMessageId) {
      return;
    }
    setDeleteDialogError(null);
    try {
      await deleteMessage.mutateAsync(deleteDialogMessageId);
      setDeleteDialogMessageId(null);
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.message
          : "This message could not be deleted. Please try again.";
      setDeleteDialogError(message);
    }
  }, [activeConversationId, deleteDialogMessageId, deleteMessage]);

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
      closingConversationIdRef.current = hiddenConversationId;
      setClearDialogConversation((current) =>
        current?.id === hiddenConversationId ? null : current,
      );
      setRemoveFromSidebarTarget((current) =>
        current?.id === hiddenConversationId ? null : current,
      );
      setBlockDialogTarget((current) =>
        current?.conversationId === hiddenConversationId ? null : current,
      );
      setIsProfilePopoverOpen(false);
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

  const closeGroupDrawerForDeparture = useCallback(
    (departedConversationId: string) => {
      if (
        activeConversationId !== departedConversationId &&
        conversationId !== departedConversationId
      ) {
        return;
      }
      setIsGroupDetailsOpen(false);
      setEditingMessageId(null);
      setDeleteDialogMessageId(null);
      setDeleteDialogError(null);
      setIsMessageMenuOpen(false);
    },
    [activeConversationId, conversationId],
  );

  useEffect(() => {
    useRealtimeControlStore
      .getState()
      .registerGroupDrawerCloseHandler(closeGroupDrawerForDeparture);
    return () => {
      useRealtimeControlStore.getState().registerGroupDrawerCloseHandler(null);
    };
  }, [closeGroupDrawerForDeparture]);

  const closeMessageDetailsForConversation = useCallback(
    (targetConversationId: string) => {
      if (
        activeConversationId !== targetConversationId &&
        conversationId !== targetConversationId
      ) {
        return;
      }
      setMessageDetailsMessageId(null);
      setMessageDetailsSnapshot(null);
      setIsMessageDetailsDeleted(false);
    },
    [activeConversationId, conversationId],
  );

  const markMessageDetailsDeleted = useCallback(
    (targetConversationId: string, deletedMessageId: string) => {
      if (
        activeConversationId !== targetConversationId &&
        conversationId !== targetConversationId
      ) {
        return;
      }
      if (messageDetailsMessageId === deletedMessageId) {
        setIsMessageDetailsDeleted(true);
      }
    },
    [activeConversationId, conversationId, messageDetailsMessageId],
  );

  useEffect(() => {
    const store = useRealtimeControlStore.getState();
    store.registerMessageDetailsCloseHandler(closeMessageDetailsForConversation);
    store.registerMessageDetailsDeletedHandler(markMessageDetailsDeleted);
    return () => {
      const latest = useRealtimeControlStore.getState();
      latest.registerMessageDetailsCloseHandler(null);
      latest.registerMessageDetailsDeletedHandler(null);
    };
  }, [closeMessageDetailsForConversation, markMessageDetailsDeleted]);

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
      detailQuery.data.type !== "dm" ||
      !detailQuery.data.partner ||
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
    if (closingConversationIdRef.current !== null && conversationId !== closingConversationIdRef.current) {
      closingConversationIdRef.current = null;
    }
    if (!user || !conversationId || activeConversation !== null || isConversationsLoading) {
      return;
    }

    if (closingConversationIdRef.current === conversationId) {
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

  const handleOpenRemoveFromSidebarDialog = useCallback(
    (targetId: string) => {
      const target =
        conversations.find((c) => c.id === targetId) ??
        (activeConversation?.id === targetId ? activeConversation : null);
      if (!target) {
        return;
      }
      setActionError(null);
      setRemoveFromSidebarTarget(target);
    },
    [activeConversation, conversations],
  );

  const handleCancelRemoveFromSidebarDialog = useCallback(() => {
    if (!removeDepartedGroup.isPending) {
      setRemoveFromSidebarTarget(null);
    }
  }, [removeDepartedGroup.isPending]);

  const handleConfirmRemoveFromSidebarDialog = useCallback(async () => {
    if (!removeFromSidebarTarget) {
      return;
    }
    const targetId = removeFromSidebarTarget.id;
    setActionError(null);
    try {
      await removeDepartedGroup.mutateAsync(targetId);
      setRemoveFromSidebarTarget(null);
    } catch (error) {
      setRemoveFromSidebarTarget(null);
      const message =
        error instanceof ApiError
          ? error.message
          : "Could not remove this group from your sidebar. Please check your connection and try again.";
      setActionError(message);
    }
  }, [removeDepartedGroup, removeFromSidebarTarget]);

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
    setIsProfilePopoverOpen(false);
    setIsGroupDetailsOpen(false);
    setBlockDialogTarget(null);
  }, [activeConversationId]);

  const handleOpenProfile = useCallback(() => {
    setIsProfilePopoverOpen(true);
  }, []);

  const handleCloseProfile = useCallback(() => {
    setIsProfilePopoverOpen(false);
  }, []);

  const handleOpenBlockDialog = useCallback((conversation: ConversationSummary) => {
    if (!conversation.partnerId) {
      return;
    }
    setActionError(null);
    setIsProfilePopoverOpen(false);
    setBlockDialogTarget({
      userId: conversation.partnerId,
      displayName: conversation.title,
      conversationId: conversation.id,
    });
  }, []);

  const handleCancelBlockDialog = useCallback(() => {
    if (!blockUser.isPending) {
      setBlockDialogTarget(null);
    }
  }, [blockUser.isPending]);

  const handleConfirmBlockDialog = useCallback(async () => {
    if (!blockDialogTarget) {
      return;
    }
    const targetUserId = blockDialogTarget.userId;
    setActionError(null);
    try {
      await blockUser.mutateAsync(targetUserId);
      setBlockDialogTarget(null);
    } catch (error) {
      setBlockDialogTarget(null);
      const message =
        error instanceof ApiError && error.code === "rate_limited"
          ? error.message
          : "Could not block this user. Please check your connection and try again.";
      setActionError(message);
    }
  }, [blockDialogTarget, blockUser]);

  const handleUnblockUser = useCallback(
    async (partnerId: string) => {
      setActionError(null);
      try {
        await unblockUser.mutateAsync(partnerId);
        setIsProfilePopoverOpen(false);
      } catch (error) {
        const message =
          error instanceof ApiError && error.code === "rate_limited"
            ? error.message
            : "Could not unblock this user. Please check your connection and try again.";
        setActionError(message);
      }
    },
    [unblockUser],
  );

  const activeHeaderMenuItems = useMemo<ConversationActionMenuItem[]>(() => {
    if (!activeConversation || activeConversation.type === "group") {
      return [];
    }
    const items: ConversationActionMenuItem[] = [
      {
        id: "view-profile",
        label: "View profile",
        icon: User,
        disabled:
          blockUser.isPending ||
          unblockUser.isPending ||
          hideConversation.isPending ||
          clearConversation.isPending,
        onSelect: () => handleOpenProfile(),
      },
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
    if (activeConversation.partnerId) {
      if (activeConversation.isBlockedByMe) {
        const partnerId = activeConversation.partnerId;
        items.push({
          id: "unblock-user",
          label: "Unblock",
          icon: UserCheck,
          disabled:
            blockUser.isPending ||
            unblockUser.isPending ||
            hideConversation.isPending ||
            clearConversation.isPending,
          onSelect: () => {
            void handleUnblockUser(partnerId);
          },
        });
      } else {
        items.push({
          id: "block-user",
          label: "Block",
          icon: Ban,
          destructive: true,
          disabled:
            blockUser.isPending ||
            unblockUser.isPending ||
            hideConversation.isPending ||
            clearConversation.isPending,
          onSelect: () => handleOpenBlockDialog(activeConversation),
        });
      }
    }
    return items;
  }, [
    activeConversation,
    blockUser.isPending,
    clearConversation.isPending,
    handleHideConversation,
    handleOpenBlockDialog,
    handleOpenClearDialog,
    handleOpenProfile,
    handleUnblockUser,
    hideConversation.isPending,
    unblockUser.isPending,
  ]);

  const isDepartedGroup =
    activeConversation !== null &&
    activeConversation.type === "group" &&
    (activeConversation.membershipStatus === "left" ||
      activeConversation.membershipStatus === "removed");

  useEffect(() => {
    if (!isDepartedGroup || !activeConversationId) {
      return;
    }
    setIsGroupDetailsOpen(false);
    setEditingMessageId(null);
    setDeleteDialogMessageId(null);
    setDeleteDialogError(null);
    setMessageDetailsMessageId(null);
    setMessageDetailsSnapshot(null);
    setIsMessageDetailsDeleted(false);
    setIsMessageMenuOpen(false);
    useDraftStore.getState().clearDraft(activeConversationId);
  }, [activeConversationId, isDepartedGroup]);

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

  const activeSearchToggleButton = activeConversation ? (
    <Button
      ref={searchToggleRef}
      type="button"
      variant="ghost"
      size="icon"
      aria-label="Search messages in conversation"
      aria-expanded={isSearchOpen}
      onClick={handleToggleSearch}
      className="min-h-11 min-w-11 shrink-0 focus-visible:ring-offset-card"
    >
      <Search aria-hidden="true" className="h-5 w-5" />
    </Button>
  ) : null;

  const activeSearchBar =
    activeConversation && isSearchOpen ? (
      <ConversationSearchBar
        query={searchRawQuery}
        onQueryChange={handleSearchQueryChange}
        onDebouncedQueryChange={setSearchDebouncedQuery}
        totalMatches={searchTotalMatches}
        activeIndex={boundedSearchIndex}
        hasCompletedSearch={
          searchDebouncedQuery.length > 0 &&
          messageSearchQuery.isFetched &&
          !messageSearchQuery.isError
        }
        isLoading={messageSearchQuery.isFetching}
        errorMessage={searchErrorMessage}
        onPrevious={handlePreviousSearchMatch}
        onNext={handleNextSearchMatch}
        onClose={handleCloseSearch}
        restoreFocusRef={searchToggleRef}
      />
    ) : null;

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

  const isBlockedDm =
    activeConversation !== null &&
    activeConversation.type !== "group" &&
    Boolean(activeConversation.isBlockedByMe);
  const isDmBlockedEitherDirection =
    resolvedActiveConversation !== null &&
    resolvedActiveConversation.type !== "group" &&
    resolvedActiveConversation.partnerPresence === null;
  const activeTypers =
    isBlockedDm || isDmBlockedEitherDirection || isDepartedGroup || !rawActiveTypers
      ? []
      : rawActiveTypers.filter((typer) => typer.userId !== user.id);
  const activeTypingLabel = formatTypingLabel(activeTypers);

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
        initialFirstUnreadSeq={activeConversation.firstUnreadSeq ?? null}
        initialUnreadCount={activeConversation.unreadCount ?? 0}
        ownSendSignal={ownSendSignal}
        onMarkRead={handleMarkRead}
        canModifyMessages={isDepartedGroup ? false : (activeConversation.canModifyMessages ?? true)}
        canReply={!isBlockedDm && !isDepartedGroup}
        editingMessageId={editingMessageId}
        highlightedMessageId={highlightedMessageId}
        searchHighlightQuery={isSearchOpen ? searchDebouncedQuery : undefined}
        activeSearchMessageId={activeSearchMessageId}
        jumpNotice={jumpNotice}
        onReply={handleReplyToMessage}
        onJumpToMessage={(id) => {
          void handleJumpToMessage(id);
        }}
        onStartEdit={handleStartEditMessage}
        onSaveEdit={handleSaveEditMessage}
        onCancelEdit={handleCancelEditMessage}
        onRequestDelete={handleRequestDeleteMessage}
        onOpenMessageDetails={handleOpenMessageDetails}
        onMediaRejected={handleMediaRejected}
        onActionMenuOpenChange={setIsMessageMenuOpen}
        typers={activeTypers}
      />
    )
  ) : null;

  const activeProfilePopover =
    activeConversation && activeConversation.type !== "group" ? (
      <PartnerProfilePopover
        open={isProfilePopoverOpen}
        displayName={activeConversation.title}
        username={activeConversation.partnerUsername ?? ""}
        isBlockedByMe={Boolean(activeConversation.isBlockedByMe)}
        isPending={blockUser.isPending || unblockUser.isPending}
        restoreFocusRef={identityTriggerRef}
        onBlockClick={() => handleOpenBlockDialog(activeConversation)}
        onUnblockClick={() => {
          if (activeConversation.partnerId) {
            void handleUnblockUser(activeConversation.partnerId);
          }
        }}
        onClose={handleCloseProfile}
      />
    ) : null;

  const activeComposerElement = activeConversation ? (
    isBlockedDm ? (
      <BlockedComposerNotice
        displayName={activeConversation.title}
        isPending={unblockUser.isPending}
        onUnblock={() => {
          if (activeConversation.partnerId) {
            void handleUnblockUser(activeConversation.partnerId);
          }
        }}
      />
    ) : isDepartedGroup ? (
      <DepartedGroupComposerNotice
        isPending={removeDepartedGroup.isPending}
        onRemoveFromSidebar={() => handleOpenRemoveFromSidebarDialog(activeConversation.id)}
      />
    ) : (
      <MessageComposer
        conversationId={activeConversation.id}
        currentUserId={user.id}
        onSend={handleSendMessage}
        onMediaRejected={handleMediaRejected}
      />
    )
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
            notice={activeConversation ? null : actionErrorNotice}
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
            onRemoveDepartedGroup={handleOpenRemoveFromSidebarDialog}
            isRemovingDepartedGroup={removeDepartedGroup.isPending}
            onMenuOpenChange={setIsSidebarMenuOpen}
            onOpenCreateGroup={() => setIsCreateGroupOpen(true)}
            createGroupButtonRef={createGroupButtonRef}
          />

          {resolvedActiveConversation ? (
            <ConversationPanel
              conversation={resolvedActiveConversation}
              identityTriggerRef={identityTriggerRef}
              isProfilePopoverOpen={isProfilePopoverOpen}
              onOpenProfile={
                resolvedActiveConversation.type !== "group" ? handleOpenProfile : undefined
              }
              isGroupDetailsOpen={isGroupDetailsOpen}
              onOpenGroupDetails={
                resolvedActiveConversation.type === "group" && !isDepartedGroup
                  ? () => setIsGroupDetailsOpen(true)
                  : undefined
              }
              profilePopover={activeProfilePopover}
              typingLabel={activeTypingLabel}
              searchToggleButton={activeSearchToggleButton}
              searchBar={activeSearchBar}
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
      ) : resolvedActiveConversation ? (
        <ConversationPanel
          conversation={resolvedActiveConversation}
          titleHeadingRef={titleHeadingRef}
          identityTriggerRef={identityTriggerRef}
          isProfilePopoverOpen={isProfilePopoverOpen}
          onOpenProfile={
            resolvedActiveConversation.type !== "group" ? handleOpenProfile : undefined
          }
          isGroupDetailsOpen={isGroupDetailsOpen}
          onOpenGroupDetails={
            resolvedActiveConversation.type === "group" && !isDepartedGroup
              ? () => setIsGroupDetailsOpen(true)
              : undefined
          }
          profilePopover={activeProfilePopover}
          typingLabel={activeTypingLabel}
          backButton={mobileBackButton}
          searchToggleButton={activeSearchToggleButton}
          searchBar={activeSearchBar}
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
          onRemoveDepartedGroup={handleOpenRemoveFromSidebarDialog}
          isRemovingDepartedGroup={removeDepartedGroup.isPending}
          onMenuOpenChange={setIsSidebarMenuOpen}
          onOpenCreateGroup={() => setIsCreateGroupOpen(true)}
          createGroupButtonRef={createGroupButtonRef}
        />
      )}

      <CreateGroupModal
        open={isCreateGroupOpen}
        restoreFocusRef={createGroupButtonRef}
        onClose={() => setIsCreateGroupOpen(false)}
        onCreated={(conversation) => {
          handleSelectConversation(conversation.id);
        }}
      />

      <GroupDetailsDrawer
        open={isGroupDetailsOpen && activeConversation?.type === "group" && !isDepartedGroup}
        conversationId={
          activeConversation?.type === "group" && !isDepartedGroup ? activeConversation.id : null
        }
        restoreFocusRef={identityTriggerRef}
        onClose={() => setIsGroupDetailsOpen(false)}
      />

      <MessageDetailsDrawer
        open={
          messageDetailsMessageId !== null &&
          activeConversation?.type === "group" &&
          !isDepartedGroup
        }
        conversationId={
          activeConversation?.type === "group" && !isDepartedGroup ? activeConversation.id : null
        }
        message={
          (messageDetailsMessageId
            ? (feedItems.find(
                (item): item is UserMessageFeedItem =>
                  item.kind === "user_message" && item.id === messageDetailsMessageId,
              ) ?? messageDetailsSnapshot)
            : null)
        }
        isDeleted={isMessageDetailsDeleted}
        restoreFocusRef={messageDetailsTriggerRef}
        onClose={handleCloseMessageDetails}
      />

      <GroupConfirmDialog
        open={removeFromSidebarTarget !== null}
        variant="remove_from_sidebar"
        groupName={removeFromSidebarTarget?.title ?? ""}
        isPending={removeDepartedGroup.isPending}
        onCancel={handleCancelRemoveFromSidebarDialog}
        onConfirm={() => {
          void handleConfirmRemoveFromSidebarDialog();
        }}
      />

      <ClearConversationDialog
        open={clearDialogConversation !== null}
        isPending={clearConversation.isPending}
        restoreFocusRef={headerMenuTriggerRef}
        onCancel={handleCancelClearDialog}
        onConfirm={() => {
          void handleConfirmClearDialog();
        }}
      />

      <BlockUserDialog
        open={blockDialogTarget !== null}
        displayName={blockDialogTarget?.displayName ?? ""}
        isPending={blockUser.isPending}
        restoreFocusRef={headerMenuTriggerRef}
        onCancel={handleCancelBlockDialog}
        onConfirm={() => {
          void handleConfirmBlockDialog();
        }}
      />

      <DeleteMessageDialog
        open={deleteDialogMessageId !== null}
        isPending={deleteMessage.isPending}
        errorMessage={deleteDialogError}
        restoreFocusRef={deleteTriggerRef}
        onCancel={handleCancelDeleteMessage}
        onConfirm={() => {
          void handleConfirmDeleteMessage();
        }}
      />

      <Outlet />
    </div>
  );
}
