import { messages } from "@/lib/messages";

/**
 * Same-origin typed API client for staff auth (architecture.md section 1, SRS 11.2).
 * - Browser calls relative `/api/v1/*` so Next's rewrite reaches FastAPI on one origin.
 * - CSRF token lives only in module memory for this tab; never in web storage.
 */

export const API_BASE_PATH = "/api/v1";
export const CSRF_HEADER_NAME = "X-CSRF-Token";

export interface ApiErrorPayload {
  code: string;
  message: string;
  request_id: string;
  fields?: Record<string, string>;
}

export interface ApiErrorInit {
  status: number;
  code: string;
  message: string;
  requestId: string | null;
  fields?: Record<string, string>;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly fields: Record<string, string> | undefined;

  constructor(init: ApiErrorInit) {
    super(init.message);
    this.name = "ApiError";
    this.status = init.status;
    this.code = init.code;
    this.requestId = init.requestId;
    this.fields = init.fields;
  }
}

export class NetworkError extends Error {
  constructor(options?: { cause?: unknown }) {
    super(messages.errors.network, options);
    this.name = "NetworkError";
  }
}

let inMemoryCsrfToken: string | null = null;

export function getCsrfToken(): string | null {
  return inMemoryCsrfToken;
}

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export interface InviteAcceptRequest {
  token: string;
  password: string;
}

export interface InviteAcceptResponse {
  secret: string;
  otpauth_uri: string;
}

export interface InviteVerifyRequest {
  token: string;
  code: string;
}

export interface InviteVerifyResponse {
  recovery_codes: string[];
}

export type SignInRequest =
  | { email: string; password: string; code: string; recovery_code?: never }
  | { email: string; password: string; recovery_code: string; code?: never };

export interface SignInResponse {
  email: string;
  csrf_token: string;
}

export interface MeResponse {
  email: string;
  csrf_token: string;
}

export interface PasswordResetRequest {
  email: string;
}

export interface PasswordResetConfirmRequest {
  token: string;
  password: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseFields(value: unknown): Record<string, string> | undefined {
  if (!isRecord(value)) {
    return undefined;
  }
  const fields: Record<string, string> = {};
  for (const [key, entry] of Object.entries(value)) {
    if (typeof entry === "string") {
      fields[key] = entry;
    }
  }
  return Object.keys(fields).length > 0 ? fields : undefined;
}

function parseJsonSafely(raw: string): unknown {
  if (raw.trim() === "") {
    return undefined;
  }
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    return undefined;
  }
}

interface RequestOptions {
  method: "GET" | "POST";
  body?: unknown;
  csrfToken?: string | null;
  signal?: AbortSignal;
}

async function request<T>(path: string, options: RequestOptions): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (options.csrfToken !== undefined && options.csrfToken !== null) {
    headers[CSRF_HEADER_NAME] = options.csrfToken;
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_PATH}${path}`, {
      method: options.method,
      credentials: "same-origin",
      cache: "no-store",
      headers,
      body:
        options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new NetworkError({ cause: error });
  }

  const rawText = await response.text();
  const data = parseJsonSafely(rawText);

  if (!response.ok) {
    const payload: Record<string, unknown> = isRecord(data) ? data : {};
    const headerRequestId = response.headers.get("x-request-id");
    const bodyRequestId = payload.request_id;
    throw new ApiError({
      status: response.status,
      code: typeof payload.code === "string" ? payload.code : "HTTP_ERROR",
      message:
        typeof payload.message === "string" && payload.message !== ""
          ? payload.message
          : messages.errors.httpFallback(response.status),
      requestId:
        typeof bodyRequestId === "string" && bodyRequestId !== ""
          ? bodyRequestId
          : headerRequestId,
      fields: parseFields(payload.fields),
    });
  }

  return data as T;
}

export function acceptInvite(
  input: InviteAcceptRequest,
  signal?: AbortSignal,
): Promise<InviteAcceptResponse> {
  return request<InviteAcceptResponse>("/auth/invite/accept", {
    method: "POST",
    body: { token: input.token, password: input.password },
    signal,
  });
}

export function verifyInvite(
  input: InviteVerifyRequest,
  signal?: AbortSignal,
): Promise<InviteVerifyResponse> {
  return request<InviteVerifyResponse>("/auth/invite/verify", {
    method: "POST",
    body: { token: input.token, code: input.code },
    signal,
  });
}

export async function signIn(
  input: SignInRequest,
  signal?: AbortSignal,
): Promise<SignInResponse> {
  // Build the body explicitly so only one second factor is ever serialized.
  const body: {
    email: string;
    password: string;
    code?: string;
    recovery_code?: string;
  } = {
    email: input.email,
    password: input.password,
  };
  if ("recovery_code" in input && typeof input.recovery_code === "string") {
    body.recovery_code = input.recovery_code;
  } else if (typeof input.code === "string") {
    body.code = input.code;
  }

  const result = await request<SignInResponse>("/auth/sign-in", {
    method: "POST",
    body,
    signal,
  });
  setCsrfToken(result.csrf_token);
  return result;
}

export async function getMe(signal?: AbortSignal): Promise<MeResponse> {
  try {
    const result = await request<MeResponse>("/auth/me", {
      method: "GET",
      signal,
    });
    setCsrfToken(result.csrf_token);
    return result;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      setCsrfToken(null);
    }
    throw error;
  }
}

export function requestPasswordReset(
  input: PasswordResetRequest,
  signal?: AbortSignal,
): Promise<Record<string, boolean>> {
  return request<Record<string, boolean>>("/auth/password-reset/request", {
    method: "POST",
    body: { email: input.email },
    signal,
  });
}

export function confirmPasswordReset(
  input: PasswordResetConfirmRequest,
  signal?: AbortSignal,
): Promise<Record<string, boolean>> {
  return request<Record<string, boolean>>("/auth/password-reset/confirm", {
    method: "POST",
    body: { token: input.token, password: input.password },
    signal,
  });
}

export async function signOut(signal?: AbortSignal): Promise<void> {
  const csrf = inMemoryCsrfToken;
  try {
    await request<Record<string, unknown>>("/auth/sign-out", {
      method: "POST",
      csrfToken: csrf,
      signal,
    });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      setCsrfToken(null);
    }
    throw error;
  }
  setCsrfToken(null);
}
