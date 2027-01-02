import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import StaffHomePage from "@/app/staff/page";
import { setCsrfToken } from "@/lib/api";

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

describe("/staff session page", () => {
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

  it("redirects to /staff/sign-in on 401 from /auth/me and calls /me only once", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(401, {
        code: "SESSION_EXPIRED",
        message: "Your session has expired. Please sign in again.",
        request_id: "req-staff-401",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<StaffHomePage />);

    await waitFor(() =>
      expect(mockReplace).toHaveBeenCalledWith("/staff/sign-in"),
    );
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/me",
      expect.objectContaining({ method: "GET", credentials: "same-origin" }),
    );
  });

  it("shows email once loaded, never polls, and signs out with X-CSRF-Token", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(200, {
          email: "staff@example.org",
          csrf_token: "csrf-staff",
        }),
      )
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    render(<StaffHomePage />);

    expect(await screen.findByText("staff@example.org")).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(fetchMock).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    const [signOutUrl, signOutInit] = fetchMock.mock.calls[1] as [
      string,
      RequestInit,
    ];
    expect(signOutUrl).toBe("/api/v1/auth/sign-out");
    expect(signOutInit.method).toBe("POST");
    expect(
      (signOutInit.headers as Record<string, string>)["X-CSRF-Token"],
    ).toBe("csrf-staff");
    await waitFor(() =>
      expect(mockReplace).toHaveBeenCalledWith("/staff/sign-in"),
    );
  });

  it("shows error and retry button (no polling) when /auth/me fails with non-401", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(503, {
        code: "SERVICE_UNAVAILABLE",
        message:
          "The service is temporarily unavailable. Please try again later.",
        request_id: "req-503",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<StaffHomePage />);

    expect(await screen.findByRole("alert")).toHaveTextContent("req-503");
    expect(
      screen.getByRole("button", { name: "Try again" }),
    ).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
