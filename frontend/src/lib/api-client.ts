import type { ApiErrorEnvelope, AuthSessionResponse } from "@/features/accounts/types";
import {
  broadcastTokenRotated,
  clearAuthSession,
  getStoredRefreshToken,
  useAuthStore,
} from "@/lib/auth-store";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  "",
);

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: Record<string, string[]>;
  readonly retryAfterSeconds: number | null;

  constructor(params: {
    status: number;
    code: string;
    message: string;
    fieldErrors?: Record<string, string[]>;
    retryAfterSeconds?: number | null;
  }) {
    super(params.message);
    this.name = "ApiError";
    this.status = params.status;
    this.code = params.code;
    this.fieldErrors = params.fieldErrors ?? {};
    this.retryAfterSeconds = params.retryAfterSeconds ?? null;
  }
}

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  skipAuth?: boolean;
  skipRefresh?: boolean;
}

function buildUrl(path: string): string {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  const retryAfterHeader = response.headers.get("Retry-After");
  const parsedRetry = retryAfterHeader ? Number.parseInt(retryAfterHeader, 10) : Number.NaN;
  const retryAfterSeconds = Number.isFinite(parsedRetry) ? parsedRetry : null;

  try {
    const data = (await response.json()) as Partial<ApiErrorEnvelope>;
    if (data.error && typeof data.error.message === "string") {
      return new ApiError({
        status: response.status,
        code: data.error.code ?? `http_${response.status}`,
        message: data.error.message,
        fieldErrors: data.error.field_errors ?? {},
        retryAfterSeconds,
      });
    }
  } catch {
    // Non-JSON error body fallback.
  }

  return new ApiError({
    status: response.status,
    code: `http_${response.status}`,
    message: "Something went wrong. Please try again.",
    retryAfterSeconds,
  });
}

async function executeRefreshCall(refreshToken: string): Promise<Response> {
  return fetch(buildUrl("/api/v1/auth/refresh"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
}

async function performLockedRefresh(): Promise<boolean> {
  const run = async (): Promise<boolean> => {
    const initialToken = getStoredRefreshToken();
    if (!initialToken) {
      clearAuthSession({ broadcast: false });
      return false;
    }

    let response = await executeRefreshCall(initialToken);

    if (response.status === 409) {
      const error = await parseErrorResponse(response);
      if (error.code === "refresh_in_progress") {
        const latestToken = getStoredRefreshToken();
        if (!latestToken) {
          clearAuthSession({ broadcast: false });
          return false;
        }
        response = await executeRefreshCall(latestToken);
      } else {
        throw error;
      }
    }

    if (!response.ok) {
      if (response.status === 401) {
        clearAuthSession({ broadcast: false });
      }
      return false;
    }

    const session = (await response.json()) as AuthSessionResponse;
    useAuthStore.getState().setSession(session);
    broadcastTokenRotated(session.user);
    return true;
  };

  if (typeof navigator !== "undefined" && navigator.locks?.request) {
    return navigator.locks.request("rtc_auth_refresh", run);
  }
  return run();
}

let inflightRefresh: Promise<boolean> | null = null;

export async function refreshSessionSingleFlight(): Promise<boolean> {
  if (inflightRefresh) {
    return inflightRefresh;
  }
  inflightRefresh = performLockedRefresh().finally(() => {
    inflightRefresh = null;
  });
  return inflightRefresh;
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const { body, skipAuth = false, skipRefresh = false, headers: rawHeaders, ...rest } = options;
  const headers = new Headers(rawHeaders);

  let serializedBody: BodyInit | undefined;
  if (body !== undefined) {
    headers.set("Content-Type", "application/json");
    serializedBody = JSON.stringify(body);
  }

  if (!skipAuth) {
    const token = useAuthStore.getState().accessToken;
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  let response = await fetch(buildUrl(path), {
    ...rest,
    headers,
    body: serializedBody,
  });

  if (response.status === 401 && !skipAuth && !skipRefresh) {
    const refreshed = await refreshSessionSingleFlight();
    if (refreshed) {
      const retryHeaders = new Headers(headers);
      const freshToken = useAuthStore.getState().accessToken;
      if (freshToken) {
        retryHeaders.set("Authorization", `Bearer ${freshToken}`);
      }
      response = await fetch(buildUrl(path), {
        ...rest,
        headers: retryHeaders,
        body: serializedBody,
      });
    }
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
