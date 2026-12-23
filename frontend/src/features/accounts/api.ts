import { useMutation, useQueryClient } from "@tanstack/react-query";
import type {
  AuthSessionResponse,
  LoginPayload,
  RegisterPayload,
} from "@/features/accounts/types";
import { apiRequest } from "@/lib/api-client";
import { useAuthStore } from "@/lib/auth-store";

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
