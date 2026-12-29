import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import StaffSignInPage from "@/app/staff/sign-in/page";
import { setCsrfToken } from "@/lib/api";
import { messages } from "@/lib/messages";
import { buildSignInPayload } from "@/features/staff/schemas";

const { mockPush, mockReplace } = vi.hoisted(() => ({
  mockPush: vi.fn(),
  mockReplace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: mockReplace }),
}));

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("sign-in second factor (send exactly one)", () => {
  beforeEach(() => {
    mockPush.mockReset();
    mockReplace.mockReset();
    setCsrfToken(null);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    setCsrfToken(null);
  });

  it("buildSignInPayload sends only `code` in authenticator mode even if recoveryCode has text", () => {
    const payload = buildSignInPayload({
      factorMode: "code",
      email: " staff@example.org ",
      password: "typed password",
      code: "123456",
      recoveryCode: "RECOVERY-UNUSED",
    });
    expect(payload).toEqual({
      email: "staff@example.org",
      password: "typed password",
      code: "123456",
    });
    expect("recovery_code" in payload).toBe(false);
    expect(Object.keys(payload).sort()).toEqual(["code", "email", "password"]);
  });

  it("buildSignInPayload sends only `recovery_code` in recovery mode even if code has digits", () => {
    const payload = buildSignInPayload({
      factorMode: "recovery",
      email: "staff@example.org",
      password: "typed password",
      code: "654321",
      recoveryCode: " RECOVERY-USED ",
    });
    expect(payload).toEqual({
      email: "staff@example.org",
      password: "typed password",
      recovery_code: "RECOVERY-USED",
    });
    expect("code" in payload).toBe(false);
    expect(Object.keys(payload).sort()).toEqual([
      "email",
      "password",
      "recovery_code",
    ]);
  });

  it("UI submits `code` only and navigates to /staff on success", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(200, {
        email: "staff@example.org",
        csrf_token: "csrf-ui-1",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<StaffSignInPage />);

    fireEvent.change(screen.getByLabelText(/Email address/), {
      target: { value: "staff@example.org" },
    });
    fireEvent.change(screen.getByLabelText(/^Password/), {
      target: { value: "my password" },
    });
    fireEvent.change(screen.getByLabelText(/6-digit authenticator code/), {
      target: { value: "123456" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: messages.signIn.submitButton }),
    );

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/sign-in");
    const body = JSON.parse(init.body as string) as Record<string, unknown>;
    expect(body).toEqual({
      email: "staff@example.org",
      password: "my password",
      code: "123456",
    });
    expect("recovery_code" in body).toBe(false);

    await waitFor(() => expect(mockPush).toHaveBeenCalledWith("/staff"));
  });

  it("UI submits `recovery_code` only after switching mode and keeps typed email", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(200, {
        email: "staff@example.org",
        csrf_token: "csrf-ui-2",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<StaffSignInPage />);

    fireEvent.change(screen.getByLabelText(/Email address/), {
      target: { value: "staff@example.org" },
    });
    fireEvent.change(screen.getByLabelText(/^Password/), {
      target: { value: "my password" },
    });
    fireEvent.change(screen.getByLabelText(/6-digit authenticator code/), {
      target: { value: "999999" },
    });

    fireEvent.click(
      screen.getByRole("button", { name: messages.signIn.useRecoveryButton }),
    );
    const recoveryInput = await screen.findByLabelText(/Recovery code/);
    expect(screen.getByLabelText(/Email address/)).toHaveValue(
      "staff@example.org",
    );
    expect(screen.getByLabelText(/^Password/)).toHaveValue("my password");

    fireEvent.change(recoveryInput, { target: { value: "REC-0001-ABCD" } });
    fireEvent.click(
      screen.getByRole("button", { name: messages.signIn.submitButton }),
    );

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const body = JSON.parse(
      (fetchMock.mock.calls[0]?.[1] as RequestInit).body as string,
    ) as Record<string, unknown>;
    expect(body).toEqual({
      email: "staff@example.org",
      password: "my password",
      recovery_code: "REC-0001-ABCD",
    });
    expect("code" in body).toBe(false);
  });
});
