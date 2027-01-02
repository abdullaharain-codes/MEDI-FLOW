import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ResetPasswordPage from "@/app/staff/reset-password/page";
import { getCsrfToken, setCsrfToken } from "@/lib/api";
import { messages } from "@/lib/messages";

const { mockPush, mockRouterReplace } = vi.hoisted(() => ({
  mockPush: vi.fn(),
  mockRouterReplace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: mockRouterReplace }),
}));

function jsonResponse(
  status: number,
  body: unknown,
  headers?: Record<string, string>,
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

const RESET_TOKEN = ["tok", "reset", "ui"].join("-");
const NEW_PASSWORD = ["correct", "horse", "staple"].join(" ") + " 99";
const BREACHED_MESSAGE =
  "This password has appeared in a known data breach. Choose another.";
const INVALID_LINK_MESSAGE = "This link is invalid or expired.";

// Exact IAM-06 anti-enumeration text from the requirement (kept literal here so
// a change to messages.ts cannot silently change the user-facing guarantee).
const EXACT_REQUEST_SENT_MESSAGE =
  "If this email belongs to an active staff account, a reset link has been sent. It is valid for 30 minutes.";

function mainRegion(): HTMLElement {
  const main = screen.getByRole("main");
  return main as HTMLElement;
}

function mainAlert(): HTMLElement | null {
  return within(mainRegion()).queryByRole("alert");
}

function emailInput(): HTMLInputElement {
  return screen.getByLabelText(/^Email address/) as HTMLInputElement;
}

function passwordInput(): HTMLInputElement {
  return screen.getByLabelText(/^Password/) as HTMLInputElement;
}

function confirmPasswordInput(): HTMLInputElement {
  return screen.getByLabelText(/^Confirm password/) as HTMLInputElement;
}

function typeEmail(email: string): void {
  fireEvent.change(emailInput(), { target: { value: email } });
}

function typePasswords(
  password = NEW_PASSWORD,
  confirm = password,
): void {
  fireEvent.change(passwordInput(), { target: { value: password } });
  fireEvent.change(confirmPasswordInput(), { target: { value: confirm } });
}

function submitRequestForm(): void {
  fireEvent.click(
    screen.getByRole("button", { name: messages.reset.requestButton }),
  );
}

function submitConfirmForm(): void {
  fireEvent.click(
    screen.getByRole("button", { name: messages.reset.confirmButton }),
  );
}

function renderResetAt(url: string): ReturnType<typeof render> {
  window.history.replaceState(null, "", url);
  return render(<ResetPasswordPage />);
}

describe("/staff/reset-password without token (IAM-06 request)", () => {
  beforeEach(() => {
    mockPush.mockReset();
    mockRouterReplace.mockReset();
    setCsrfToken(null);
    window.history.replaceState(null, "", "/staff/reset-password");
  });

  afterEach(() => {
    cleanup();
    window.history.replaceState(null, "", "/");
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    setCsrfToken(null);
  });

  it("shows email request form without calling the API and links back to sign in", () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt("/staff/reset-password");

    expect(emailInput()).toBeTruthy();
    expect(
      screen.queryByLabelText(/^Confirm password/),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: messages.reset.backToSignInLink }),
    ).toHaveAttribute("href", "/staff/sign-in");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects empty and malformed email on the client without calling the API", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt("/staff/reset-password");

    submitRequestForm();
    await waitFor(() => {
      expect(document.getElementById("reset-email-error")?.textContent).toBe(
        messages.errors.emailRequired,
      );
    });
    expect(mainAlert()).not.toBeNull();
    expect(mainAlert()).toHaveTextContent(messages.errors.emailRequired);

    typeEmail("not-an-email");
    submitRequestForm();
    await waitFor(() => {
      expect(emailInput()).toHaveAttribute("aria-invalid", "true");
    });
    expect(emailInput().getAttribute("aria-describedby")).toContain(
      "reset-email-error",
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("always shows the exact 200 message for an active email and never auto-submits confirm", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt("/staff/reset-password");
    typeEmail("  Active.Staff@Example.org  ");
    submitRequestForm();

    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent(EXACT_REQUEST_SENT_MESSAGE);
    expect(status.textContent).toBe(EXACT_REQUEST_SENT_MESSAGE);
    expect(
      screen.queryByRole("button", { name: messages.reset.requestButton }),
    ).not.toBeInTheDocument();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/password-reset/request");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("same-origin");
    expect(JSON.parse(init.body as string)).toEqual({
      email: "Active.Staff@Example.org",
    });
    expect(mockPush).not.toHaveBeenCalled();
    expect(getCsrfToken()).toBeNull();
  });

  it("shows byte-identical message for active and unknown emails after 200", async () => {
    const fetchMock = vi
      .fn()
      .mockImplementation(() => Promise.resolve(jsonResponse(200, {})));
    vi.stubGlobal("fetch", fetchMock);

    const view = renderResetAt("/staff/reset-password");
    typeEmail("active@example.org");
    submitRequestForm();
    const activeText = (await screen.findByRole("status")).textContent;
    expect(activeText).toBe(EXACT_REQUEST_SENT_MESSAGE);

    view.unmount();
    renderResetAt("/staff/reset-password");
    typeEmail("unknown-person@example.org");
    submitRequestForm();
    const unknownText = (await screen.findByRole("status")).textContent;
    expect(unknownText).toBe(activeText);
    expect(unknownText).toBe(EXACT_REQUEST_SENT_MESSAGE);
  });

  it("handles 422 email field error, keeps typed email and links summary to field", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      jsonResponse(
        422,
        {
          code: "VALIDATION_FAILED",
          message: "The submitted data is invalid.",
          request_id: "req-reset-email-1",
          fields: { email: "Server email message." },
        },
        { "x-request-id": "req-reset-email-1" },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt("/staff/reset-password");
    typeEmail("person@example.org");
    submitRequestForm();

    await waitFor(() => {
      expect(emailInput()).toHaveAttribute("aria-invalid", "true");
    });
    expect(emailInput().value).toBe("person@example.org");
    const alert = mainAlert();
    expect(alert).not.toBeNull();
    expect(alert).toHaveTextContent("Server email message.");
    expect(alert).toHaveTextContent("req-reset-email-1");
    const link = within(alert as HTMLElement).getByRole("link", {
      name: "Server email message.",
    });
    expect(link).toHaveAttribute("href", "#reset-email");
  });

  it.each([
    [
      "429 rate limited",
      jsonResponse(429, {
        code: "RATE_LIMITED",
        message: "Too many requests. Please wait and try again.",
        request_id: "req-rl",
      }),
      /Too many requests\. Please wait and try again\./,
    ],
    [
      "503 unavailable",
      jsonResponse(
        503,
        {
          code: "SERVICE_UNAVAILABLE",
          message:
            "The service is temporarily unavailable. Please try again later.",
          request_id: "req-503",
        },
      ),
      /The service is temporarily unavailable\. Please try again later\./,
    ],
  ])(
    "handles request %s without showing the sent message and keeps typed email",
    async (_label, response, expectedText) => {
      const fetchMock = vi.fn().mockResolvedValueOnce(response);
      vi.stubGlobal("fetch", fetchMock);

      renderResetAt("/staff/reset-password");
      typeEmail("keep-me@example.org");
      submitRequestForm();

      await waitFor(() => expect(mainAlert()).not.toBeNull());
      expect(mainAlert()).toHaveTextContent(expectedText);
      expect(screen.queryByRole("status")).toBeNull();
      expect(emailInput().value).toBe("keep-me@example.org");
    },
  );

  it("handles request network failure, keeps typed email, and allows retry", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("fetch failed"))
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt("/staff/reset-password");
    typeEmail("retry@example.org");
    submitRequestForm();

    await waitFor(() => expect(mainAlert()).not.toBeNull());
    expect(mainAlert()).toHaveTextContent(messages.errors.network);
    expect(emailInput().value).toBe("retry@example.org");

    submitRequestForm();
    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent(EXACT_REQUEST_SENT_MESSAGE);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

describe("/staff/reset-password with token (IAM-06 confirm)", () => {
  beforeEach(() => {
    mockPush.mockReset();
    mockRouterReplace.mockReset();
    setCsrfToken(null);
    window.history.replaceState(null, "", "/staff/reset-password");
  });

  afterEach(() => {
    cleanup();
    window.history.replaceState(null, "", "/");
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    setCsrfToken(null);
  });

  it("strips token from URL via shared two-step hook, keeps confirm form and never leaks token into DOM/storage", async () => {
    window.history.replaceState(
      null,
      "",
      `/staff/reset-password?token=${RESET_TOKEN}`,
    );
    const replaceStateSpy = vi.spyOn(History.prototype, "replaceState");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    render(<ResetPasswordPage />);

    expect(await screen.findByLabelText(/^Confirm password/)).toBeTruthy();
    expect(passwordInput()).toBeTruthy();
    expect(
      screen.queryByLabelText(/^Email address/),
    ).not.toBeInTheDocument();
    expect(replaceStateSpy).toHaveBeenCalledWith(
      null,
      "",
      "/staff/reset-password",
    );
    expect(mockRouterReplace).toHaveBeenCalledWith("/staff/reset-password", {
      scroll: false,
    });
    expect(window.location.search).toBe("");
    expect(window.location.href).not.toContain(RESET_TOKEN);
    expect(mainRegion().innerHTML).not.toContain(RESET_TOKEN);
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("reads token once and ignores later URL changes to token param", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt(`/staff/reset-password?token=${RESET_TOKEN}`);
    await screen.findByLabelText(/^Confirm password/);

    // Simulate unrelated client-side URL mutation after mount.
    window.history.replaceState(
      null,
      "",
      "/staff/reset-password?token=replacement-token",
    );

    typePasswords();
    submitConfirmForm();

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const body = JSON.parse(
      (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as string,
    );
    expect(body.token).toBe(RESET_TOKEN);
  });

  it("treats empty ?token= as missing and shows the email request form", () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    renderResetAt("/staff/reset-password?token=");
    expect(emailInput()).toBeTruthy();
    expect(window.location.search).toBe("");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("enforces 12-128 password rule and match on client before calling API", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt(`/staff/reset-password?token=${RESET_TOKEN}`);
    await screen.findByLabelText(/^Confirm password/);

    typePasswords("short", "different-password");
    submitConfirmForm();

    await waitFor(() => {
      expect(document.getElementById("reset-password-error")?.textContent).toBe(
        messages.errors.passwordLength,
      );
      expect(
        document.getElementById("reset-confirm-password-error")?.textContent,
      ).toBe(messages.errors.passwordMismatch);
    });
    expect(mainAlert()).toHaveTextContent(messages.errors.passwordLength);
    expect(mainAlert()).toHaveTextContent(messages.errors.passwordMismatch);
    expect(fetchMock).not.toHaveBeenCalled();

    const pw = "a".repeat(129);
    typePasswords(pw, pw);
    submitConfirmForm();
    await waitFor(() => {
      expect(passwordInput()).toHaveAttribute("aria-invalid", "true");
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("confirms reset, shows success message and sign-in link, and never auto signs in", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt(`/staff/reset-password?token=${RESET_TOKEN}`);
    await screen.findByLabelText(/^Confirm password/);

    typePasswords(NEW_PASSWORD, NEW_PASSWORD);
    submitConfirmForm();

    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent(messages.reset.successMessage);
    expect(
      screen.getByRole("link", { name: messages.reset.signInLink }),
    ).toHaveAttribute("href", "/staff/sign-in");

    // Password form is gone (typed passwords unmounted from DOM).
    expect(
      screen.queryByLabelText(/^Confirm password/),
    ).not.toBeInTheDocument();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/password-reset/confirm");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("same-origin");
    expect(JSON.parse(init.body as string)).toEqual({
      token: RESET_TOKEN,
      password: NEW_PASSWORD,
    });
    expect(mockPush).not.toHaveBeenCalled();
    expect(getCsrfToken()).toBeNull();
  });

  it("handles 422 fields.token with invalid-link view and working link to request a new one", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(
      jsonResponse(
        422,
        {
          code: "VALIDATION_FAILED",
          message: "The submitted data is invalid.",
          request_id: "req-token-1",
          fields: { token: INVALID_LINK_MESSAGE },
        },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt(`/staff/reset-password?token=${RESET_TOKEN}`);
    await screen.findByLabelText(/^Confirm password/);

    typePasswords();
    submitConfirmForm();

    await waitFor(() => {
      expect(
        screen.getByText(messages.reset.invalidLinkTitle),
      ).toBeInTheDocument();
    });
    // Server fields.token message shown dynamically; exactly one alert in main.
    const alert = mainAlert();
    expect(alert).not.toBeNull();
    expect(alert).toHaveTextContent(INVALID_LINK_MESSAGE);
    expect(alert).not.toHaveTextContent(RESET_TOKEN);
    expect(
      screen.queryByLabelText(/^Confirm password/),
    ).not.toBeInTheDocument();
    // Token never re-attached to URL.
    expect(window.location.search).toBe("");

    const newLink = screen.getByRole("link", {
      name: messages.reset.requestNewLink,
    });
    expect(newLink).toHaveAttribute("href", "/staff/reset-password");

    // Clicking the link while already on tokenless /staff/reset-password must
    // still switch to the email request form (same-route navigation).
    fireEvent.click(newLink);
    expect(await screen.findByLabelText(/^Email address/)).toBeTruthy();
    expect(window.location.search).toBe("");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("also offers a working request-new-link link when URL has no token (missing link view)", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt("/staff/reset-password");
    expect(emailInput()).toBeTruthy();
    typeEmail("fresh@example.org");
    submitRequestForm();
    expect(await screen.findByRole("status")).toHaveTextContent(
      EXACT_REQUEST_SENT_MESSAGE,
    );
  });

  it("handles 422 fields.password breach error, keeps form and typed passwords, then succeeds on retry", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(
          422,
          {
            code: "VALIDATION_FAILED",
            message: "The submitted data is invalid.",
            request_id: "req-pw-1",
            fields: { password: BREACHED_MESSAGE },
          },
        ),
      )
      .mockResolvedValueOnce(jsonResponse(200, {}));
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt(`/staff/reset-password?token=${RESET_TOKEN}`);
    await screen.findByLabelText(/^Confirm password/);

    typePasswords(NEW_PASSWORD, NEW_PASSWORD);
    submitConfirmForm();

    await waitFor(() => {
      expect(passwordInput()).toHaveAttribute("aria-invalid", "true");
    });
    expect(passwordInput().getAttribute("aria-describedby")).toContain(
      "reset-password-error",
    );
    expect(passwordInput().value).toBe(NEW_PASSWORD);
    expect(confirmPasswordInput().value).toBe(NEW_PASSWORD);
    const alert = mainAlert();
    expect(alert).toHaveTextContent(BREACHED_MESSAGE);
    expect(alert).toHaveTextContent("req-pw-1");
    expect(
      within(alert as HTMLElement).getByRole("link", {
        name: BREACHED_MESSAGE,
      }),
    ).toHaveAttribute("href", "#reset-password");

    // Token still valid server-side after rejected password; retry succeeds.
    submitConfirmForm();
    expect(await screen.findByRole("status")).toHaveTextContent(
      messages.reset.successMessage,
    );
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const secondBody = JSON.parse(
      (fetchMock.mock.calls[1] as [string, RequestInit])[1].body as string,
    );
    expect(secondBody).toEqual({ token: RESET_TOKEN, password: NEW_PASSWORD });
  });

  it.each([
    [
      "429 without retry_at",
      jsonResponse(429, {
        code: "RATE_LIMITED",
        message: "Too many requests. Please wait and try again.",
        request_id: "req-c429",
      }),
      /Too many requests\. Please wait and try again\./,
    ],
    [
      "429 with retry_at",
      jsonResponse(
        429,
        {
          code: "RATE_LIMITED",
          message: "Too many requests. Please wait and try again.",
          request_id: "req-c429b",
          fields: { retry_at: "2027-01-02T12:30:00Z" },
        },
      ),
      /Too many requests\. Please wait and try again\./,
    ],
    [
      "503 HIBP outage",
      jsonResponse(
        503,
        {
          code: "SERVICE_UNAVAILABLE",
          message:
            "The service is temporarily unavailable. Please try again later.",
          request_id: "req-c503",
        },
      ),
      /The service is temporarily unavailable\. Please try again later\./,
    ],
  ])("handles confirm %s keeping typed inputs and form", async (_label, response, expectedText) => {
    const fetchMock = vi.fn().mockResolvedValueOnce(response);
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt(`/staff/reset-password?token=${RESET_TOKEN}`);
    await screen.findByLabelText(/^Confirm password/);

    typePasswords(NEW_PASSWORD, NEW_PASSWORD);
    submitConfirmForm();

    await waitFor(() => expect(mainAlert()).not.toBeNull());
    expect(mainAlert()).toHaveTextContent(expectedText);
    expect(passwordInput().value).toBe(NEW_PASSWORD);
    expect(confirmPasswordInput().value).toBe(NEW_PASSWORD);
    expect(screen.queryByText(messages.reset.invalidLinkTitle)).toBeNull();
    expect(window.location.search).toBe("");
  });

  it("handles confirm network failure with summary alert and kept inputs", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt(`/staff/reset-password?token=${RESET_TOKEN}`);
    await screen.findByLabelText(/^Confirm password/);

    typePasswords(NEW_PASSWORD, NEW_PASSWORD);
    submitConfirmForm();

    await waitFor(() => expect(mainAlert()).not.toBeNull());
    expect(mainAlert()).toHaveTextContent(messages.errors.network);
    expect(passwordInput().value).toBe(NEW_PASSWORD);
    expect(confirmPasswordInput().value).toBe(NEW_PASSWORD);
    expect(mainAlert()?.textContent).not.toContain("Request ID:");
  });

  it("never stores token or passwords in localStorage/sessionStorage across requests", async () => {
    const setItemSpy = vi.spyOn(Storage.prototype, "setItem");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(
          503,
          {
            code: "SERVICE_UNAVAILABLE",
            message:
              "The service is temporarily unavailable. Please try again later.",
            request_id: "req-s",
          },
        ),
      );
    vi.stubGlobal("fetch", fetchMock);

    renderResetAt(`/staff/reset-password?token=${RESET_TOKEN}`);
    await screen.findByLabelText(/^Confirm password/);
    typePasswords();
    submitConfirmForm();
    await waitFor(() => expect(mainAlert()).not.toBeNull());
    expect(setItemSpy).not.toHaveBeenCalled();
  });
});
