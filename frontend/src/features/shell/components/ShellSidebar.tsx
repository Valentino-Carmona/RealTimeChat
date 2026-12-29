import { EyeOff, LogOut, MessageSquare, Settings, Trash2, Users } from "lucide-react";
import { useEffect, useRef, type ReactNode, type Ref, type RefObject } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import type { UserProfile } from "@/features/accounts/types";
import { ConversationActionMenu } from "@/features/conversations/components/ConversationActionMenu";
import { SidebarFilterTabs } from "@/features/conversations/components/SidebarFilterTabs";
import type { SidebarFilter } from "@/features/conversations/types";
import { formatSidebarActivityTime } from "@/features/messaging/date-format";
import { EmptyStatePanel } from "@/features/shell/components/EmptyStatePanel";
import type { ConversationSummary } from "@/features/shell/conversation-data";
import type { ViewportMode } from "@/features/shell/use-viewport-mode";
import { cn } from "@/lib/utils";

export interface ShellSidebarProps {
  user: UserProfile;
  conversations: readonly ConversationSummary[];
  activeConversationId: string | null;
  viewportMode: ViewportMode;
  isSigningOut: boolean;
  onSelectConversation: (conversationId: string) => void;
  onSignOut: () => void;
  onRegisterItemRef?: (conversationId: string, element: HTMLButtonElement | null) => void;
  listContainerRef?: Ref<HTMLElement>;
  notice?: ReactNode;
  directorySearch?: ReactNode;
  isDirectorySearchActive?: boolean;
  activeFilter?: SidebarFilter;
  onFilterChange?: (filter: SidebarFilter) => void;
  hasMoreConversations?: boolean;
  isFetchingNextPage?: boolean;
  onLoadMoreConversations?: () => void;
  onHideConversation?: (conversationId: string) => void;
  isHidingConversation?: boolean;
  onRemoveDepartedGroup?: (conversationId: string) => void;
  isRemovingDepartedGroup?: boolean;
  onMenuOpenChange?: (open: boolean) => void;
  onOpenCreateGroup?: () => void;
  createGroupButtonRef?: RefObject<HTMLButtonElement | null>;
}

const FILTER_EMPTY_STATE: Record<
  Exclude<SidebarFilter, "all">,
  { readonly heading: string; readonly description: string }
> = {
  dm: {
    heading: "No direct messages yet",
    description: "Search for someone above to start a conversation.",
  },
  groups: {
    heading: "No groups yet",
    description: "Create a group or wait to be added to one.",
  },
  unread: {
    heading: "You're all caught up",
    description: "No unread conversations right now.",
  },
};

export function ShellSidebar({
  user,
  conversations,
  activeConversationId,
  viewportMode,
  isSigningOut,
  onSelectConversation,
  onSignOut,
  onRegisterItemRef,
  listContainerRef,
  notice,
  directorySearch,
  isDirectorySearchActive = false,
  activeFilter = "all",
  onFilterChange,
  hasMoreConversations = false,
  isFetchingNextPage = false,
  onLoadMoreConversations,
  onHideConversation,
  isHidingConversation = false,
  onRemoveDepartedGroup,
  isRemovingDepartedGroup = false,
  onMenuOpenChange,
  onOpenCreateGroup,
  createGroupButtonRef,
}: ShellSidebarProps) {
  const isDesktop = viewportMode === "desktop";
  const Landmark = isDesktop ? "aside" : "main";
  const sentinelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const sentinel = sentinelRef.current;
    if (
      !sentinel ||
      !hasMoreConversations ||
      isFetchingNextPage ||
      !onLoadMoreConversations ||
      typeof IntersectionObserver === "undefined"
    ) {
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          onLoadMoreConversations();
        }
      },
      { rootMargin: "120px" },
    );

    observer.observe(sentinel);
    return () => {
      observer.disconnect();
    };
  }, [hasMoreConversations, isFetchingNextPage, onLoadMoreConversations]);

  return (
    <Landmark
      aria-label="Conversations"
      className={cn(
        "flex h-full min-w-0 flex-col bg-card text-card-foreground",
        isDesktop ? "w-80 shrink-0 border-r border-border lg:w-[360px]" : "w-full flex-1",
      )}
    >
      <header className="flex shrink-0 flex-col gap-2 border-b border-border px-3 py-3 md:px-4">
        <div className="flex min-w-0 items-center gap-3">
          <span
            aria-hidden="true"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground"
          >
            <MessageSquare aria-hidden="true" className="h-4 w-4" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate whitespace-pre text-sm font-semibold leading-snug text-foreground">
              {user.display_name}
            </p>
            <p className="truncate text-xs leading-snug text-muted-foreground">
              @{user.username}
            </p>
          </div>
        </div>

        <nav
          aria-label="Account actions"
          className="flex flex-wrap items-center gap-2"
        >
          {onOpenCreateGroup && (
            <Button
              ref={createGroupButtonRef}
              variant="outline"
              size="sm"
              type="button"
              className="min-h-11 shrink-0 focus-visible:ring-offset-card"
              onClick={onOpenCreateGroup}
            >
              <Users aria-hidden="true" className="h-4 w-4" />
              <span>New group</span>
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            className="shrink-0 focus-visible:ring-offset-card"
            asChild
          >
            <Link to="/settings">
              <Settings aria-hidden="true" className="h-4 w-4" />
              <span>Account settings</span>
            </Link>
          </Button>
          <Button
            variant="ghost"
            size="sm"
            type="button"
            className="shrink-0 focus-visible:ring-offset-card"
            disabled={isSigningOut}
            onClick={onSignOut}
          >
            <LogOut aria-hidden="true" className="h-4 w-4" />
            <span>{isSigningOut ? "Signing out..." : "Sign out"}</span>
          </Button>
        </nav>
      </header>

      {notice}

      {directorySearch && (
        <div className="shrink-0 border-b border-border px-3 py-2.5 md:px-4">
          {directorySearch}
        </div>
      )}

      {onFilterChange && (
        <div className="shrink-0 border-b border-border px-3 py-2 md:px-4">
          <SidebarFilterTabs value={activeFilter} onChange={onFilterChange} />
        </div>
      )}

      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        {isDirectorySearchActive ? null : conversations.length === 0 ? (
          activeFilter !== "all" ? (
            <div
              role="status"
              className="flex flex-1 flex-col items-center justify-center px-6 py-10 text-center"
            >
              {isDesktop ? (
                <h2 className="max-w-sm text-balance text-sm font-medium text-foreground">
                  {FILTER_EMPTY_STATE[activeFilter].heading}
                </h2>
              ) : (
                <h1 className="max-w-sm text-balance text-xl font-semibold tracking-tight text-foreground">
                  {FILTER_EMPTY_STATE[activeFilter].heading}
                </h1>
              )}
              <p className="mt-2 max-w-sm text-pretty text-sm leading-relaxed text-muted-foreground">
                {FILTER_EMPTY_STATE[activeFilter].description}
              </p>
            </div>
          ) : isDesktop ? (
            <div className="flex flex-1 flex-col items-center justify-center px-6 py-10 text-center">
              <h2 className="text-sm font-medium text-muted-foreground">
                No conversations yet
              </h2>
            </div>
          ) : (
            <EmptyStatePanel variant="mobile-zero" />
          )
        ) : (
          <>
            {!isDesktop && (
              <h1 className="shrink-0 px-4 pb-1 pt-3 text-lg font-semibold tracking-tight text-foreground">
                Conversations
              </h1>
            )}
            <nav
              ref={listContainerRef}
              tabIndex={-1}
              aria-label="Conversation list"
              className="flex flex-col gap-1 p-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
            >
              {conversations.map((conversation) => {
                const isActive = conversation.id === activeConversationId;
                const unreadCount = conversation.unreadCount ?? 0;
                const badgeText = unreadCount >= 100 ? "99+" : String(unreadCount);
                const activityLabel = conversation.effectiveActivityAt
                  ? formatSidebarActivityTime(conversation.effectiveActivityAt)
                  : "";
                const rawPreview = conversation.lastMessagePreview ?? "";
                let previewText = rawPreview;
                if (rawPreview) {
                  if (conversation.type === "group") {
                    if (conversation.lastMessageKind === "system_notice") {
                      previewText = rawPreview;
                    } else if (conversation.lastMessageIsDeleted) {
                      previewText = "This message was deleted";
                    } else if (conversation.lastMessageKind === "user_message") {
                      if (conversation.lastMessageSenderId === user.id) {
                        previewText = `You: ${rawPreview}`;
                      } else if (conversation.lastMessageSenderDisplayName) {
                        previewText = `${conversation.lastMessageSenderDisplayName}: ${rawPreview}`;
                      }
                    }
                  } else if (
                    !conversation.lastMessageIsDeleted &&
                    conversation.lastMessageSenderId === user.id
                  ) {
                    previewText = `You: ${rawPreview}`;
                  }
                }

                const isDepartedGroup =
                  conversation.type === "group" &&
                  (conversation.membershipStatus === "left" ||
                    conversation.membershipStatus === "removed");
                const showDmHideMenu =
                  Boolean(onHideConversation) && conversation.type !== "group";
                const showDepartedGroupMenu =
                  Boolean(onRemoveDepartedGroup) && isDepartedGroup;
                const showRowMenu = showDmHideMenu || showDepartedGroupMenu;

                const selectButton = (
                  <button
                    key={showRowMenu ? undefined : conversation.id}
                    ref={(element) => {
                      onRegisterItemRef?.(conversation.id, element);
                    }}
                    type="button"
                    data-conversation-id={conversation.id}
                    aria-current={isActive ? "page" : undefined}
                    onClick={() => onSelectConversation(conversation.id)}
                    className={cn(
                      "flex min-h-[56px] min-w-0 flex-col justify-center gap-0.5 rounded-md px-3 py-2 text-left transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card",
                      showRowMenu
                        ? "flex-1"
                        : cn(
                            "w-full",
                            isActive
                              ? "bg-accent text-accent-foreground"
                              : "text-foreground hover:bg-muted",
                          ),
                    )}
                  >
                    <div className="flex w-full min-w-0 items-baseline justify-between gap-2">
                      <span className="min-w-0 flex-1 truncate whitespace-pre text-sm font-medium leading-snug">
                        {conversation.title}
                      </span>
                      {activityLabel && (
                        <span
                          className={cn(
                            "shrink-0 text-xs tabular-nums leading-snug",
                            isActive ? "text-accent-foreground/85" : "text-muted-foreground",
                          )}
                        >
                          {activityLabel}
                        </span>
                      )}
                    </div>
                    <div className="flex w-full min-w-0 items-center justify-between gap-2">
                      <span
                        className={cn(
                          "min-h-[1rem] min-w-0 flex-1 truncate text-xs leading-snug",
                          isActive ? "text-accent-foreground/85" : "text-muted-foreground",
                        )}
                      >
                        {previewText}
                      </span>
                      {unreadCount > 0 && (
                        <span
                          aria-label={`${unreadCount} unread message${unreadCount === 1 ? "" : "s"}`}
                          className="inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-unread-badge px-1.5 text-[11px] font-semibold tabular-nums leading-none text-unread-badge-foreground"
                        >
                          {badgeText}
                        </span>
                      )}
                    </div>
                  </button>
                );

                if (!showRowMenu) {
                  return selectButton;
                }

                const menuItems = showDepartedGroupMenu && onRemoveDepartedGroup
                  ? [
                      {
                        id: "remove-from-sidebar",
                        label: "Remove from sidebar",
                        icon: Trash2,
                        destructive: true,
                        disabled: isRemovingDepartedGroup,
                        onSelect: () => onRemoveDepartedGroup(conversation.id),
                      },
                    ]
                  : onHideConversation
                    ? [
                        {
                          id: "hide-chat",
                          label: "Hide chat",
                          icon: EyeOff,
                          disabled: isHidingConversation,
                          onSelect: () => onHideConversation(conversation.id),
                        },
                      ]
                    : [];

                return (
                  <div
                    key={conversation.id}
                    className={cn(
                      "flex min-w-0 items-center rounded-md pr-1 transition-colors duration-150",
                      isActive
                        ? "bg-accent text-accent-foreground"
                        : "text-foreground hover:bg-muted",
                    )}
                  >
                    {selectButton}
                    <ConversationActionMenu
                      triggerLabel={`Conversation actions for ${conversation.title}`}
                      disabled={showDepartedGroupMenu ? isRemovingDepartedGroup : isHidingConversation}
                      onOpenChange={onMenuOpenChange}
                      items={menuItems}
                    />
                  </div>
                );
              })}
            </nav>
            {hasMoreConversations && (
              <div className="shrink-0 px-2 pb-3 pt-1">
                <div ref={sentinelRef} aria-hidden="true" className="h-1 w-full" />
                <Button
                  variant="outline"
                  size="sm"
                  type="button"
                  disabled={isFetchingNextPage}
                  onClick={onLoadMoreConversations}
                  className="min-h-11 w-full focus-visible:ring-offset-card"
                >
                  {isFetchingNextPage ? "Loading more..." : "Load more conversations"}
                </Button>
              </div>
            )}
          </>
        )}
      </div>
    </Landmark>
  );
}
