import { LogOut, MessageSquare, Settings } from "lucide-react";
import type { ReactNode, Ref } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import type { UserProfile } from "@/features/accounts/types";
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
}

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
}: ShellSidebarProps) {
  const isDesktop = viewportMode === "desktop";
  const Landmark = isDesktop ? "aside" : "main";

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

      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        {isDirectorySearchActive ? null : conversations.length === 0 ? (
          isDesktop ? (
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
                return (
                  <button
                    key={conversation.id}
                    ref={(element) => {
                      onRegisterItemRef?.(conversation.id, element);
                    }}
                    type="button"
                    data-conversation-id={conversation.id}
                    aria-current={isActive ? "page" : undefined}
                    onClick={() => onSelectConversation(conversation.id)}
                    className={cn(
                      "flex min-h-11 w-full min-w-0 flex-col items-start justify-center rounded-md px-3 py-2 text-left transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-card",
                      isActive
                        ? "bg-accent text-accent-foreground"
                        : "text-foreground hover:bg-muted",
                    )}
                  >
                    <span className="w-full truncate whitespace-pre text-sm font-medium leading-snug">
                      {conversation.title}
                    </span>
                    {conversation.partnerUsername && (
                      <span
                        className={cn(
                          "w-full truncate text-xs leading-snug",
                          isActive ? "text-accent-foreground/80" : "text-muted-foreground",
                        )}
                      >
                        @{conversation.partnerUsername}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>
          </>
        )}
      </div>
    </Landmark>
  );
}
