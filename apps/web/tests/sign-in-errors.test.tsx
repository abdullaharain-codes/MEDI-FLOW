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

const { mockPush } = vi.hoisted(() => ({ mockPush: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: vi.fn() }),
}));

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function fillCredentials(email = "staff@example.org") {
  fireEvent.change(screen.getByLabelText(/Email address/), {
    target: { value: email },
  });
  fireEvent.change(screen.getByLabelText(/^Password/), {
    target: { value: "my typed password" },
  });
  fireEvent.change(screen.getByLabelText(/6-digit authenticator code/), {
    target: { value: "123456" },
  });
}

function submitSignIn() {
  fireEvent.click(
    screen.getByRole("button", { name: messages.signIn.submitButton }),
  );
}

describe("sign-in forgot password link (IAM-06)", () => {
  beforeEach(() => {
    mockPush.mockReset();
    setCsrfToken(null);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    setCsrfToken(null);
  });

  it('shows "Forgot password?" linking to /staff/reset-password', () => {
    render(<StaffSignInPage />);
    const link = screen.getByRole("link", {
      name: messages.signIn.forgotPasswordLink,
    });
    expect(link.textContent).toBe("Forgot password?");
    expect(link).toHaveAttribute("href", "/staff/reset-password");
  });
});

describe("/staff/sign-in error handling", () => {
  beforeEach(() => {
    mockPush.mockReset();
    setCsrfToken(null);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    setCsrfToken(null);
  });

  it("handles 401 INVALID_CREDENTIALS with message, request ID and typed email kept", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(401, {
          code: "INVALID_CREDENTIALS",
          message: "Invalid email, password or verification code.",
          request_id: "req-signin-401",
        }),
      ),
    );

    render(<StaffSignInPage />);
    fillCredentials("keep.me@example.org");
    submitSignIn();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "Invalid email, password or verification code.",
    );
    expect(alert).toHaveTextContent("req-signin-401");
    expect(screen.getByLabelText(/Email address/)).toHaveValue(
      "keep.me@example.org",
    );
    expect(mockPush).not.toHaveBeenCalled();
  });

  it("handles 429 with fields.retry_at by showing local time and keeping email", async () => {
    const retryIso = "2030-06-15T14:35:00.000Z";
    const expectedLocal = new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "medium",
    }).format(new Date(retryIso));

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(429, {
          code: "RATE_LIMITED",
          message: "Too many requests. Please wait and try again.",
          request_id: "req-lockout",
          fields: { retry_at: retryIso },
        }),
      ),
    );

    render(<StaffSignInPage />);
    fillCredentials("locked@example.org");
    submitSignIn();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(expectedLocal);
    expect(alert).toHaveTextContent("req-lockout");
    expect(screen.getByLabelText(/Email address/)).toHaveValue(
      "locked@example.org",
    );
  });

  it("handles 429 without fields.retry_at without inventing a retry time", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(429, {
          code: "RATE_LIMITED",
          message: "Too many requests. Please wait and try again.",
          request_id: "req-ip-429",
        }),
      ),
    );

    render(<StaffSignInPage />);
    fillCredentials("ratelimit@example.org");
    submitSignIn();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "Too many requests. Please wait and try again.",
    );
    expect(alert).toHaveTextContent(messages.signIn.rateLimitHelp);
    expect(alert).not.toHaveTextContent(messages.signIn.tryAgainAtLabel);
    expect(screen.getByLabelText(/Email address/)).toHaveValue(
      "ratelimit@example.org",
    );
  });

  it("handles 422 VALIDATION_FAILED with field errors linked to inputs and keeps email", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(422, {
          code: "VALIDATION_FAILED",
          message: "The submitted data is invalid.",
          request_id: "req-422-signin",
          fields: { email: "Value is too long." },
        }),
      ),
    );

    render(<StaffSignInPage />);
    fillCredentials("long@example.org");
    submitSignIn();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("req-422-signin");
    await waitFor(() =>
      expect(screen.getByLabelText(/Email address/)).toHaveAttribute(
        "aria-invalid",
        "true",
      ),
    );
    expect(screen.getByLabelText(/Email address/)).toHaveValue(
      "long@example.org",
    );
  });

  it("handles network failure with helpful message and keeps typed email", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
    );

    render(<StaffSignInPage />);
    fillCredentials("offline@example.org");
    submitSignIn();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(messages.errors.network);
    expect(screen.getByLabelText(/Email address/)).toHaveValue(
      "offline@example.org",
    );
  });
});
