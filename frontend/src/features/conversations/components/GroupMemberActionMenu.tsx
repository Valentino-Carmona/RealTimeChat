import { ShieldCheck, ShieldOff, UserMinus } from "lucide-react";
import { useRef, useState } from "react";
import {
  useRemoveGroupMember,
  useUpdateGroupMemberRole,
} from "@/features/conversations/api";
import {
  ConversationActionMenu,
  type ConversationActionMenuItem,
} from "@/features/conversations/components/ConversationActionMenu";
import { GroupConfirmDialog } from "@/features/conversations/components/GroupConfirmDialog";
import type { GroupMemberResponse, GroupRole } from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";

const LAST_ADMIN_CANNOT_DEMOTE_MESSAGE =
  "A group must have at least one Admin. Promote another member or leave the group instead.";

export interface GroupMemberActionMenuProps {
  conversationId: string;
  groupName: string;
  member: GroupMemberResponse;
  viewerRole: GroupRole;
  currentUserId: string;
  activeAdminCount?: number;
  onError?: (message: string) => void;
  onActionStart?: () => void;
}

export function GroupMemberActionMenu({
  conversationId,
  groupName,
  member,
  viewerRole,
  currentUserId,
  activeAdminCount = 1,
  onError,
  onActionStart,
}: GroupMemberActionMenuProps) {
  const removeMember = useRemoveGroupMember(conversationId);
  const updateMemberRole = useUpdateGroupMemberRole(conversationId);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);

  if (viewerRole !== "admin") {
    return null;
  }

  const isSelf = member.id === currentUserId;
  const isTargetAdmin = member.role === "admin";
  const isBusy = removeMember.isPending || updateMemberRole.isPending;

  const handleRoleChange = async (nextRole: GroupRole) => {
    onActionStart?.();
    if (isSelf && nextRole === "member" && activeAdminCount <= 1) {
      onError?.(LAST_ADMIN_CANNOT_DEMOTE_MESSAGE);
      return;
    }
    try {
      await updateMemberRole.mutateAsync({
        memberUserId: member.id,
        role: nextRole,
      });
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.message
          : "Could not update member role right now. Please check your connection and try again.";
      onError?.(message);
    }
  };

  const items: ConversationActionMenuItem[] = [];

  if (isSelf) {
    items.push({
      id: "step-down",
      label: "Step down as Admin",
      icon: ShieldOff,
      disabled: isBusy,
      onSelect: () => {
        void handleRoleChange("member");
      },
    });
  } else {
    items.push({
      id: isTargetAdmin ? "demote" : "promote",
      label: isTargetAdmin ? "Remove as Admin" : "Make Admin",
      icon: isTargetAdmin ? ShieldOff : ShieldCheck,
      disabled: isBusy,
      onSelect: () => {
        void handleRoleChange(isTargetAdmin ? "member" : "admin");
      },
    });
    items.push({
      id: "remove",
      label: "Remove from group",
      icon: UserMinus,
      destructive: true,
      disabled: isBusy,
      onSelect: () => {
        onActionStart?.();
        setIsConfirmOpen(true);
      },
    });
  }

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
        disabled={isBusy}
        triggerRef={triggerRef}
      />
      {!isSelf && (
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
      )}
    </>
  );
}
