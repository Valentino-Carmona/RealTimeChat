import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import type {
  AuthSessionResponse,
  LoginPayload,
  MessageResponse,
  PasswordRecoveryConfirmPayload,
  RecoveryTokenValidResponse,
  RegisterPayload,
  UpdateDisplayNamePayload,
  UserProfile,
} from "@/features/accounts/types";
import {
  COMBINED_SEARCH_QUERY_KEY,
  CONVERSATIONS_QUERY_KEY,
  DIRECTORY_SEARCH_QUERY_KEY,
} from "@/features/conversations/api";
import { useDraftStore } from "@/features/messaging/draft-store";
import { apiRequest } from "@/lib/api-client";
import {
  clearAuthSession,
  getStoredRefreshToken,
  useAuthStore,
} from "@/lib/auth-store";

export const CURRENT_USER_QUERY_KEY = ["currentUser"] as const;

export function useRegister() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: RegisterPayload) =>
      apiRequest<AuthSessionResponse>("/api/v1/auth/register", {
        method: "POST",
        body: payload,
        skipAuth: true,
        skipRefresh: true,
      }),
    onSuccess: (session) => {
      useAuthStore.getState().setSession(session);
      queryClient.setQueryData(CURRENT_USER_QUERY_KEY, session.user);
    },
  });
}

export function useLogin() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: LoginPayload) =>
      apiRequest<AuthSessionResponse>("/api/v1/auth/login", {
        method: "POST",
        body: payload,
        skipAuth: true,
        skipRefresh: true,
      }),
    onSuccess: (session) => {
      useAuthStore.getState().setSession(session);
      queryClient.setQueryData(CURRENT_USER_QUERY_KEY, session.user);
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  return useMutation({
    mutationFn: () => {
      const refreshToken = getStoredRefreshToken();
      return apiRequest<void>("/api/v1/auth/logout", {
        method: "POST",
        body: refreshToken ? { refresh_token: refreshToken } : {},
        skipRefresh: true,
      });
    },
    onSettled: () => {
      clearAuthSession({ broadcast: true });
      useDraftStore.getState().clearAllDrafts();
      queryClient.clear();
      navigate("/login", { replace: true });
    },
  });
}

export function useRequestPasswordRecovery() {
  return useMutation({
    mutationFn: (email: string) =>
      apiRequest<MessageResponse>("/api/v1/auth/password-recovery/request", {
        method: "POST",
        body: { email },
        skipAuth: true,
        skipRefresh: true,
      }),
  });
}

export function useValidatePasswordRecoveryToken() {
  return useMutation({
    mutationFn: (token: string) =>
      apiRequest<RecoveryTokenValidResponse>("/api/v1/auth/password-recovery/validate", {
        method: "POST",
        body: { token },
        skipAuth: true,
        skipRefresh: true,
      }),
  });
}

export function useConfirmPasswordRecovery() {
  return useMutation({
    mutationFn: (payload: PasswordRecoveryConfirmPayload) =>
      apiRequest<MessageResponse>("/api/v1/auth/password-recovery/confirm", {
        method: "POST",
        body: payload,
        skipAuth: true,
        skipRefresh: true,
      }),
  });
}

export function useUpdateDisplayName() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (payload: UpdateDisplayNamePayload) =>
      apiRequest<UserProfile>("/api/v1/users/me", {
        method: "PATCH",
        body: payload,
      }),
    onSuccess: (updatedUser) => {
      useAuthStore.getState().setUser(updatedUser);
      queryClient.setQueryData(CURRENT_USER_QUERY_KEY, updatedUser);
      void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: DIRECTORY_SEARCH_QUERY_KEY });
      void queryClient.invalidateQueries({ queryKey: COMBINED_SEARCH_QUERY_KEY });
    },
  });
}
