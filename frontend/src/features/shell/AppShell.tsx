import { useNavigate, useParams } from "react-router-dom";
import { useLogout } from "@/features/accounts/api";
import { ConversationPanel } from "@/features/shell/components/ConversationPanel";
import { ShellSidebar } from "@/features/shell/components/ShellSidebar";
import { useConversations } from "@/features/shell/conversation-data";
import { useViewportMode } from "@/features/shell/use-viewport-mode";
import { useAuthStore } from "@/lib/auth-store";

export interface AppShellProps {
  onSignOut?: () => void;
  isSigningOut?: boolean;
}

export function AppShell({ onSignOut, isSigningOut = false }: AppShellProps) {
  const user = useAuthStore((state) => state.user);
  const logout = useLogout();
  const viewportMode = useViewportMode();
  const conversations = useConversations();
  const { conversationId } = useParams();
  const navigate = useNavigate();

  const handleSignOut = onSignOut ?? (() => logout.mutate());
  const signingOut = isSigningOut || logout.isPending;

  if (!user) {
    return null;
  }

  const activeConversation = conversationId
    ? (conversations.find((conversation) => conversation.id === conversationId) ?? null)
    : null;

  const handleSelectConversation = (nextConversationId: string) => {
    navigate(`/conversations/${encodeURIComponent(nextConversationId)}`);
  };

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-background text-foreground">
      <ShellSidebar
        user={user}
        conversations={conversations}
        activeConversationId={activeConversation?.id ?? null}
        viewportMode={viewportMode}
        isSigningOut={signingOut}
        onSelectConversation={handleSelectConversation}
        onSignOut={handleSignOut}
      />

      {viewportMode === "desktop" &&
        (activeConversation ? (
          <ConversationPanel conversation={activeConversation} />
        ) : (
          <main
            aria-label="Conversation"
            className="flex h-full min-w-0 flex-1 flex-col items-center justify-center bg-background px-6 py-10 text-center"
          >
            <h1 className="max-w-lg text-2xl font-semibold tracking-tight text-foreground">
              {conversations.length === 0 ? "Start a conversation" : "Select a conversation"}
            </h1>
          </main>
        ))}
    </div>
  );
}
