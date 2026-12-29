import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AcceptInvitePage from "@/app/staff/accept-invite/page";
import { setCsrfToken } from "@/lib/api";
import { messages } from "@/lib/messages";

const { mockPush, mockRouterReplace } = vi.hoisted(() => ({
  mockPush: vi.fn(),
  mockRouterReplace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: mockRouterReplace }),
}));

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const INVITE_TOKEN = ["tok", "invite", "ui"].join("-");
const PASSWORD = ["correct", "horse", "battery"].join(" ") + " 123";
const FAKE_SECRET = ["FAKE", "SECRET"].join("");
const OTPAUTH_URI = `otpauth://totp/MediFlow%3Astaff%40example.org?secret=${FAKE_SECRET}&issuer=MediFlow`;
const RECOVERY_CODES = [
  "rc-alpha-01",
  "rc-beta-02",
  "rc-gamma-03",
  "rc-delta-04",
  "rc-epsilon-05",
  "rc-zeta-06",
  "rc-eta-07",
  "rc-theta-08",
  "rc-iota-09",
  "rc-kappa-10",
];

function typePasswords(password = PASSWORD, confirm = password) {
  fireEvent.change(screen.getByLabelText(/^Password/), {
    target: { value: password },
  });
  fireEvent.change(screen.getByLabelText(/Confirm password/), {
    target: { value: confirm },
  });
}

describe("/staff/accept-invite", () => {
  beforeEach(() => {
    mockPush.mockReset();
    mockRouterReplace.mockReset();
    setCsrfToken(null);
    window.history.replaceState(null, "", "/staff/accept-invite");
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
    });
  });

  afterEach(() => {
    cleanup();
    window.history.replaceState(null, "", "/");
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    setCsrfToken(null);
  });

  it("reads token once, removes it from the URL via history.replaceState, and still uses it", async () => {
    window.history.replaceState(
      null,
      "",
      `/staff/accept-invite?token=${INVITE_TOKEN}`,
    );
    const replaceStateSpy = vi.spyOn(History.prototype, "replaceState");

    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        jsonResponse(200, { secret: FAKE_SECRET, otpauth_uri: OTPAUTH_URI }),
      );
    vi.stubGlobal("fetch", fetchMock);

    render(<AcceptInvitePage />);

    await screen.findByLabelText(/^Password/);

    expect(replaceStateSpy).toHaveBeenCalledWith(
      null,
      "",
      "/staff/accept-invite",
    );
    expect(mockRouterReplace).toHaveBeenCalledWith("/staff/accept-invite", {
      scroll: false,
    });
    expect(window.location.pathname).toBe("/staff/accept-invite");
    expect(window.location.search).toBe("");
    expect(document.querySelector("main")?.innerHTML ?? "").not.toContain(
      INVITE_TOKEN,
    );

    typePasswords();
    fireEvent.click(
      screen.getByRole("button", { name: messages.invite.continueButton }),
    );

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/invite/accept");
    expect(JSON.parse(init.body as string)).toEqual({
      token: INVITE_TOKEN,
      password: PASSWORD,
    });
    // Token is still absent from the URL after the request.
    expect(window.location.search).toBe("");
  });

  it("completes password -> authenticator QR/verify -> one-time recovery codes -> sign-in", async () => {
    window.history.replaceState(
      null,
      "",
      `/staff/accept-invite?token=${INVITE_TOKEN}`,
    );
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(200, { secret: FAKE_SECRET, otpauth_uri: OTPAUTH_URI }),
      )
      .mockResolvedValueOnce(
        jsonResponse(200, { recovery_codes: RECOVERY_CODES }),
      );
    vi.stubGlobal("fetch", fetchMock);
    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});

    render(<AcceptInvitePage />);
    typePasswords();
    fireEvent.click(
      screen.getByRole("button", { name: messages.invite.continueButton }),
    );

    // Step 2: QR + manual secret + code
    expect(await screen.findByText(FAKE_SECRET)).toBeInTheDocument();
    expect(document.querySelector("svg")).not.toBeNull();

    fireEvent.change(screen.getByLabelText(/6-digit verification code/), {
      target: { value: "123456" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: messages.invite.verifyButton }),
    );

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/v1/auth/invite/verify");
    expect(
      JSON.parse((fetchMock.mock.calls[1]?.[1] as RequestInit).body as string),
    ).toEqual({ token: INVITE_TOKEN, code: "123456" });

    // Step 3: recovery codes shown once, copy, print, checkbox gate
    expect(await screen.findByText(RECOVERY_CODES[0]!)).toBeInTheDocument();
    expect(
      RECOVERY_CODES.every((code) => screen.queryByText(code) !== null),
    ).toBe(true);

    const continueButton = screen.getByRole("button", {
      name: messages.invite.goToSignInButton,
    });
    expect(continueButton).toBeDisabled();

    fireEvent.click(
      screen.getByRole("button", { name: messages.invite.copyButton }),
    );
    await waitFor(() =>
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
        RECOVERY_CODES.join("\n"),
      ),
    );
    expect(await screen.findByRole("status")).toHaveTextContent(
      messages.invite.copySuccess,
    );

    fireEvent.click(
      screen.getByRole("button", { name: messages.invite.printButton }),
    );
    expect(printSpy).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("checkbox"));
    expect(continueButton).toBeEnabled();

    fireEvent.click(continueButton);
    expect(mockPush).toHaveBeenCalledWith("/staff/sign-in");
    expect(document.body.textContent).not.toContain(RECOVERY_CODES[0]!);
  });

  it("shows message and no form when token is missing from URL", async () => {
    window.history.replaceState(null, "", "/staff/accept-invite");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    render(<AcceptInvitePage />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      messages.invite.missingTokenMessage,
    );
    expect(document.querySelector("form")).toBeNull();
    expect(document.querySelector("input")).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("shows API token error message and no form when server rejects invite token", async () => {
    window.history.replaceState(
      null,
      "",
      `/staff/accept-invite?token=${INVITE_TOKEN}`,
    );
    const serverTokenMessage = "Invite link is invalid or expired.";
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(422, {
          code: "VALIDATION_FAILED",
          message: "The submitted data is invalid.",
          request_id: "req-bad-token",
          fields: { token: serverTokenMessage },
        }),
      ),
    );

    render(<AcceptInvitePage />);
    typePasswords();
    fireEvent.click(
      screen.getByRole("button", { name: messages.invite.continueButton }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      serverTokenMessage,
    );
    expect(document.querySelector("form")).toBeNull();
    expect(document.querySelector("input")).toBeNull();
  });

  it("keeps typed password and shows breach/length field error and request ID on 422", async () => {
    window.history.replaceState(
      null,
      "",
      `/staff/accept-invite?token=${INVITE_TOKEN}`,
    );
    const breachMessage =
      "This password has appeared in a known data breach. Choose another.";
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(422, {
          code: "VALIDATION_FAILED",
          message: "The submitted data is invalid.",
          request_id: "req-breach-1",
          fields: { password: breachMessage },
        }),
      ),
    );

    render(<AcceptInvitePage />);
    typePasswords();
    fireEvent.click(
      screen.getByRole("button", { name: messages.invite.continueButton }),
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("req-breach-1");
    expect(screen.getByLabelText(/^Password/)).toHaveValue(PASSWORD);
    expect(screen.getByLabelText(/^Password/)).toHaveAttribute(
      "aria-invalid",
      "true",
    );
  });
});
