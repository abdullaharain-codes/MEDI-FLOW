import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  CSRF_HEADER_NAME,
  NetworkError,
  acceptInvite,
  confirmPasswordReset,
  getCsrfToken,
  getMe,
  requestPasswordReset,
  setCsrfToken,
  signIn,
  signOut,
  verifyInvite,
} from "@/lib/api";
import { messages } from "@/lib/messages";

function jsonResponse(
  status: number,
  body: unknown,
  headers?: Record<string, string>,
): Response {
  return new Response(body === undefined ? "" : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

const SESSION_RESULT = {
  email: "staff@example.org",
  csrf_token: ["csrf", "session"].join("-"),
};

describe("typed API client", () => {
  beforeEach(() => {
    setCsrfToken(null);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    setCsrfToken(null);
  });

  it("parses SRS 11.2 {code, message, request_id, fields} errors into ApiError", async () => {
    const errorBody = {
      code: "VALIDATION_FAILED",
      message: "The submitted data is invalid.",
      request_id: "req-123",
      fields: {
        password:
          "This password has appeared in a known data breach. Choose another.",
        retry_at: "2030-01-01T00:00:00Z",
      },
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse(422, errorBody)),
    );

    try {
      await acceptInvite({ token: "tok-unit", password: "a".repeat(16) });
      expect.unreachable("Expected acceptInvite to reject");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      const apiError = error as ApiError;
      expect(apiError.status).toBe(422);
      expect(apiError.code).toBe("VALIDATION_FAILED");
      expect(apiError.message).toBe(errorBody.message);
      expect(apiError.requestId).toBe("req-123");
      expect(apiError.fields).toEqual(errorBody.fields);
    }
  });

  it("parses error responses without fields and keeps request_id nullable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(401, {
          code: "INVALID_CREDENTIALS",
          message: "Invalid email, password or verification code.",
          request_id: "req-401",
        }),
      ),
    );

    await expect(
      signIn({ email: "a@example.org", password: "pw", code: "123456" }),
    ).rejects.toMatchObject({
      status: 401,
      code: "INVALID_CREDENTIALS",
      requestId: "req-401",
      fields: undefined,
    });
    expect(getCsrfToken()).toBeNull();
  });

  it("handles non-JSON error bodies with header request ID and fallback message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("<html>Bad Gateway</html>", {
          status: 502,
          headers: { "x-request-id": "req-proxy-9" },
        }),
      ),
    );

    await expect(getMe()).rejects.toMatchObject({
      status: 502,
      code: "HTTP_ERROR",
      message: messages.errors.httpFallback(502),
      requestId: "req-proxy-9",
    });
  });

  it("throws NetworkError (never raw fetch message) on network failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockRejectedValue(new TypeError("socket hang up internal detail")),
    );

    await expect(getMe()).rejects.toBeInstanceOf(NetworkError);
    await expect(getMe()).rejects.toMatchObject({
      message: messages.errors.network,
    });
  });

  it("keeps CSRF token in memory only and sends X-CSRF-Token on sign-out", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, SESSION_RESULT))
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    const storageSet = vi.spyOn(Storage.prototype, "setItem");
    const storageGet = vi.spyOn(Storage.prototype, "getItem");

    await signIn({
      email: "staff@example.org",
      password: "pw",
      code: "123456",
    });
    expect(getCsrfToken()).toBe(SESSION_RESULT.csrf_token);

    await signOut();

    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/sign-out");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("same-origin");
    const headers = init.headers as Record<string, string>;
    expect(headers[CSRF_HEADER_NAME]).toBe(SESSION_RESULT.csrf_token);
    expect(getCsrfToken()).toBeNull();
    expect(storageSet).not.toHaveBeenCalled();
    expect(storageGet).not.toHaveBeenCalled();
  });

  it("populates CSRF from getMe and clears it on 401", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(200, {
          email: "staff@example.org",
          csrf_token: "csrf-from-me",
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse(401, {
          code: "SESSION_EXPIRED",
          message: "Your session has expired. Please sign in again.",
          request_id: "req-me-401",
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const me = await getMe();
    expect(me.email).toBe("staff@example.org");
    expect(getCsrfToken()).toBe("csrf-from-me");
    const firstInit = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(firstInit.credentials).toBe("same-origin");
    expect(firstInit.method).toBe("GET");

    await expect(getMe()).rejects.toBeInstanceOf(ApiError);
    expect(getCsrfToken()).toBeNull();
  });

  it("sends only the active second factor key even if object carries extra fields", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, SESSION_RESULT))
      .mockResolvedValueOnce(jsonResponse(200, SESSION_RESULT));
    vi.stubGlobal("fetch", fetchMock);

    await signIn({
      email: "a@example.org",
      password: "pw",
      code: "123456",
      unexpected_field: "must-not-serialize",
    } as unknown as Parameters<typeof signIn>[0]);
    await signIn({
      email: "a@example.org",
      password: "pw",
      recovery_code: "REC-1",
    });

    const body1 = JSON.parse(
      (fetchMock.mock.calls[0]?.[1] as RequestInit).body as string,
    ) as Record<string, unknown>;
    const body2 = JSON.parse(
      (fetchMock.mock.calls[1]?.[1] as RequestInit).body as string,
    ) as Record<string, unknown>;
    expect(Object.keys(body1).sort()).toEqual(["code", "email", "password"]);
    expect(Object.keys(body2).sort()).toEqual([
      "email",
      "password",
      "recovery_code",
    ]);
  });

  it("verifyInvite posts token and code to same-origin /api/v1/auth/invite/verify", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(200, { recovery_codes: ["rc-one", "rc-two"] }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const result = await verifyInvite({ token: "tok-unit", code: "123456" });
    expect(result.recovery_codes).toEqual(["rc-one", "rc-two"]);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/invite/verify",
      expect.objectContaining({ method: "POST", credentials: "same-origin" }),
    );
  });

  it("requestPasswordReset posts only email to /auth/password-reset/request without touching CSRF", async () => {
    setCsrfToken("keep-csrf");
    const fetchMock = vi.fn().mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    const result = await requestPasswordReset({ email: "staff@example.org" });
    expect(result).toEqual({});
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/password-reset/request");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("same-origin");
    expect(init.cache).toBe("no-store");
    expect(new Headers(init.headers).get(CSRF_HEADER_NAME)).toBeNull();
    expect(JSON.parse(init.body as string)).toEqual({
      email: "staff@example.org",
    });
    expect(getCsrfToken()).toBe("keep-csrf");
  });

  it("confirmPasswordReset posts only token and password to /auth/password-reset/confirm and surfaces fields", async () => {
    setCsrfToken(null);
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, {}))
      .mockResolvedValueOnce(
        jsonResponse(422, {
          code: "VALIDATION_FAILED",
          message: "The submitted data is invalid.",
          request_id: "req-c1",
          fields: { token: "This link is invalid or expired." },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await confirmPasswordReset({ token: "tok-unit", password: "new-pass-12345" });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/password-reset/confirm");
    expect(JSON.parse(init.body as string)).toEqual({
      token: "tok-unit",
      password: "new-pass-12345",
    });
    expect(new Headers(init.headers).get(CSRF_HEADER_NAME)).toBeNull();
    expect(getCsrfToken()).toBeNull();

    await expect(
      confirmPasswordReset({ token: "tok-unit", password: "new-pass-12345" }),
    ).rejects.toMatchObject({
      status: 422,
      code: "VALIDATION_FAILED",
      requestId: "req-c1",
      fields: { token: "This link is invalid or expired." },
    });
  });
});
