export interface DirectoryUserEntry {
  id: string;
  display_name: string;
  username: string;
}

export interface DirectorySearchResponse {
  items: DirectoryUserEntry[];
}

export interface ConversationSummaryResponse {
  id: string;
  type: "dm";
  partner: DirectoryUserEntry;
  created_at: string;
  last_message_at: string | null;
}

export interface ConversationListResponse {
  items: ConversationSummaryResponse[];
}

export interface OpenDmResponse {
  conversation: ConversationSummaryResponse;
  created: boolean;
}
