import { ArrowLeft, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Outlet, useLocation, useNavigate, useParams } from "react-router-dom";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useLogout } from "@/features/accounts/api";
import { ConversationPanel } from "@/features/shell/components/ConversationPanel";
import { ShellSidebar } from "@/features/shell/components/ShellSidebar";
import { useConversations } from "@/features/shell/conversation-data";
import { useViewportMode } from "@/features/shell/use-viewport-mode";
import { useAuthStore } from "@/lib/auth-store";

export interface ShellLocationState {
  fromList?: boolean;
  unavailableConversation?: boolean;
}

export interface AppShellProps {
  onSignOut?: () => void;
  isSigningOut?: boolean;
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

export function AppShell({ onSignOut, isSigningOut = false }: AppShellProps) {
  const user = useAuthStore((state) => state.user);
  const logout = useLogout();
  const viewportMode = useViewportMode();
  const conversations = useConversations();
  const { conversationId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  const [showUnavailableNotice, setShowUnavailableNotice] = useState(false);
  const handledNoticeKeyRef = useRef<string | null>(null);
  const pendingRestoreConversationIdRef = useRef<string | null>(null);
  const titleHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const listContainerRef = useRef<HTMLElement | null>(null);
  const itemRefs = useRef<Map<string, HTMLButtonElement | null>>(new Map());

  const locationState = (location.state as ShellLocationState | null) ?? null;
  const fromList = locationState?.fromList === true;
  const hasUnavailableFlag = locationState?.unavailableConversation === true;

  const activeConversation = conversationId
    ? (conversations.find((conversation) => conversation.id === conversationId) ?? null)
    : null;
  const activeConversationId = activeConversation?.id ?? null;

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
      if (activeConversation?.id === nextConversationId) {
        return;
      }

      setShowUnavailableNotice(false);
      const encodedId = encodeURIComponent(nextConversationId);

      if (activeConversation === null) {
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
    [activeConversation, fromList, navigate],
  );

  const handleBackToList = useCallback(() => {
    if (!activeConversation) {
      return;
    }

    if (viewportMode === "mobile") {
      pendingRestoreConversationIdRef.current = activeConversation.id;
    } else {
      pendingRestoreConversationIdRef.current = null;
    }

    if (fromList) {
      navigate(-1);
    } else {
      navigate("/", { replace: true });
    }
  }, [activeConversation, fromList, navigate, viewportMode]);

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

  useEffect(() => {
    if (viewportMode !== "mobile" || activeConversationId !== null) {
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
  }, [activeConversationId, viewportMode]);

  useEffect(() => {
    if (!user || !conversationId || activeConversation !== null) {
      return;
    }

    navigate("/", {
      replace: true,
      state: { unavailableConversation: true } satisfies ShellLocationState,
    });
  }, [activeConversation, conversationId, navigate, user]);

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
    if (!activeConversation) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) {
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
  }, [activeConversation, handleBackToList]);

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

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-background text-foreground">
      {isDesktop ? (
        <>
          <ShellSidebar
            user={user}
            conversations={conversations}
            activeConversationId={activeConversation?.id ?? null}
            viewportMode={viewportMode}
            isSigningOut={signingOut}
            onSelectConversation={handleSelectConversation}
            onSignOut={handleSignOut}
          />

          {activeConversation ? (
            <ConversationPanel conversation={activeConversation} />
          ) : (
            <main
              aria-label="Conversation"
              className="flex h-full min-w-0 flex-1 flex-col bg-background text-foreground"
            >
              {unavailableNotice}
              <div className="flex flex-1 flex-col items-center justify-center px-6 py-10 text-center">
                <h1 className="max-w-lg text-2xl font-semibold tracking-tight text-foreground">
                  {conversations.length === 0 ? "Start a conversation" : "Select a conversation"}
                </h1>
              </div>
            </main>
          )}
        </>
      ) : activeConversation ? (
        <ConversationPanel
          conversation={activeConversation}
          titleHeadingRef={titleHeadingRef}
          backButton={mobileBackButton}
        />
      ) : (
        <ShellSidebar
          user={user}
          conversations={conversations}
          activeConversationId={null}
          viewportMode={viewportMode}
          isSigningOut={signingOut}
          onSelectConversation={handleSelectConversation}
          onSignOut={handleSignOut}
          onRegisterItemRef={handleRegisterItemRef}
          listContainerRef={listContainerRef}
          notice={unavailableNotice}
        />
      )}

      <Outlet />
    </div>
  );
}
