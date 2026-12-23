export interface UserProfile {
  id: string;
  display_name: string;
  username: string;
  email: string;
  created_at: string;
  updated_at: string;
}

export interface AuthSessionResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserProfile;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  field_errors: Record<string, string[]>;
}

export interface ApiErrorEnvelope {
  error: ApiErrorBody;
}

export interface MessageResponse {
  message: string;
}

export interface RecoveryTokenValidResponse {
  valid: boolean;
}

export interface RegisterPayload {
  display_name: string;
  username: string;
  email: string;
  password: string;
}

export interface LoginPayload {
  identifier: string;
  password: string;
}

export interface PasswordRecoveryConfirmPayload {
  token: string;
  new_password: string;
  confirm_password: string;
}

export interface UpdateDisplayNamePayload {
  display_name: string;
}
