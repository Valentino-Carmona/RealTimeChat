export interface BlockedUserEntry {
  id: string;
  display_name: string;
  username: string;
  blocked_at: string;
}

export interface BlockedUsersListResponse {
  items: BlockedUserEntry[];
}

export interface BlockUserResponse {
  blocked_user: BlockedUserEntry;
}

export interface UnblockUserResponse {
  unblocked_user_id: string;
}
