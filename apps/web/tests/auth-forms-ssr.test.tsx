import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  AuthenticatorStep,
  PasswordStep,
} from "@/features/staff/accept-invite-flow";
import {
  ConfirmResetForm,
  RequestResetForm,
  ResetPasswordFlow,
} from "@/features/staff/reset-password-flow";
import { SignInForm } from "@/features/staff/sign-in-form";
import { messages } from "@/lib/messages";

const { mockPush, mockRouterReplace } = vi.hoisted(() => ({
  mockPush: vi.fn(),
  mockRouterReplace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: mockRouterReplace }),
}));

afterEach(() => {
  window.history.replaceState(null, "", "/");
});

function formsInServerHtml(html: string): HTMLFormElement[] {
  const container = document.createElement("div");
  container.innerHTML = html;
  return Array.from(container.querySelectorAll("form"));
}

const TEST_TOKEN = ["ssr", "token", "only"].join("-");
const FAKE_OTPAUTH_URI =
  "otpauth://totp/MediFlow:test?secret=FAKESECRET012345&issuer=MediFlow";

const FORM_CASES: Array<{
  name: string;
  expectedFieldId: string;
  renderHtml: () => string;
}> = [
  {
    name: "sign-in",
    expectedFieldId: "signin-email",
    renderHtml: () => renderToString(<SignInForm />),
  },
  {
    name: "reset request",
    expectedFieldId: "reset-email",
    renderHtml: () => renderToString(<RequestResetForm />),
  },
  {
    name: "reset confirm",
    expectedFieldId: "reset-password",
    renderHtml: () =>
      renderToString(
        <ConfirmResetForm
          token={TEST_TOKEN}
          onTokenInvalid={() => {}}
          onSuccess={() => {}}
        />,
      ),
  },
  {
    name: "invite password step",
    expectedFieldId: "invite-password",
    renderHtml: () =>
      renderToString(
        <PasswordStep
          token={TEST_TOKEN}
          onAccepted={() => {}}
          onTokenInvalid={() => {}}
        />,
      ),
  },
  {
    name: "invite authenticator step",
    expectedFieldId: "invite-code",
    renderHtml: () =>
      renderToString(
        <AuthenticatorStep
          token={TEST_TOKEN}
          secret="FAKESECRET012345"
          otpauthUri={FAKE_OTPAUTH_URI}
          onVerified={() => {}}
          onTokenInvalid={() => {}}
        />,
      ),
  },
];

describe("auth forms server-rendered markup", () => {
  it.each(FORM_CASES)(
    "$name form has method=post so pre-hydration submit never uses URL query",
    ({ expectedFieldId, renderHtml }) => {
      const html = renderHtml();
      const forms = formsInServerHtml(html);
      expect(forms).toHaveLength(1);
      expect(html).toContain(`id="${expectedFieldId}"`);
      expect(forms[0]?.getAttribute("method")).toBe("post");
    },
  );
});

describe("ResetPasswordFlow server render", () => {
  it("renders only the skeleton while tokenSnapshot.kind is 'server'", () => {
    window.history.replaceState(
      null,
      "",
      `/staff/reset-password?token=${TEST_TOKEN}`,
    );
    const html = renderToString(<ResetPasswordFlow />);

    expect(html).toContain('role="status"');
    expect(html).toContain(messages.reset.loading);
    expect.soft(html).not.toContain("<form");
    expect.soft(html).not.toContain('id="reset-email"');
    expect.soft(html).not.toContain('id="reset-password"');
    expect.soft(html).not.toContain(messages.reset.requestTitle);
    expect.soft(html).not.toContain(messages.reset.confirmTitle);
  });
});
