import { UserMinus } from "lucide-react";
import { useRef, useState } from "react";
import { useRemoveGroupMember } from "@/features/conversations/api";
import {
  ConversationActionMenu,
  type ConversationActionMenuItem,
} from "@/features/conversations/components/ConversationActionMenu";
import { GroupConfirmDialog } from "@/features/conversations/components/GroupConfirmDialog";
import type { GroupMemberResponse, GroupRole } from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";

export interface GroupMemberActionMenuProps {
  conversationId: string;
  groupName: string;
  member: GroupMemberResponse;
  viewerRole: GroupRole;
  currentUserId: string;
  onError?: (message: string) => void;
  onActionStart?: () => void;
}

export function GroupMemberActionMenu({
  conversationId,
  groupName,
  member,
  viewerRole,
  currentUserId,
  onError,
  onActionStart,
}: GroupMemberActionMenuProps) {
  const removeMember = useRemoveGroupMember(conversationId);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);

  if (viewerRole !== "admin" || member.id === currentUserId) {
    return null;
  }

  const items: readonly ConversationActionMenuItem[] = [
    {
      id: "remove",
      label: "Remove from group",
      icon: UserMinus,
      destructive: true,
      disabled: removeMember.isPending,
      onSelect: () => {
        onActionStart?.();
        setIsConfirmOpen(true);
      },
    },
  ];

  const handleConfirmRemove = async () => {
    try {
      await removeMember.mutateAsync(member.id);
      setIsConfirmOpen(false);
    } catch (error) {
      setIsConfirmOpen(false);
      const message =
        error instanceof ApiError
          ? error.message
          : "Could not remove this member right now. Please check your connection and try again.";
      onError?.(message);
    }
  };

  return (
    <>
      <ConversationActionMenu
        triggerLabel={`Member actions for ${member.display_name}`}
        items={items}
        disabled={removeMember.isPending}
        triggerRef={triggerRef}
      />
      <GroupConfirmDialog
        open={isConfirmOpen}
        variant="remove_member"
        groupName={groupName}
        targetDisplayName={member.display_name}
        isPending={removeMember.isPending}
        restoreFocusRef={triggerRef}
        onCancel={() => {
          if (!removeMember.isPending) {
            setIsConfirmOpen(false);
          }
        }}
        onConfirm={() => {
          void handleConfirmRemove();
        }}
      />
    </>
  );
}
