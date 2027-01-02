import { z } from "zod";

import type { SignInRequest } from "@/lib/api";
import { messages } from "@/lib/messages";

export const MIN_PASSWORD_LENGTH = 12;
export const MAX_PASSWORD_LENGTH = 128;
export const SIGN_IN_MAX_PASSWORD_LENGTH = 256;
export const MAX_EMAIL_LENGTH = 254;
export const MAX_RECOVERY_CODE_LENGTH = 64;

// Same pattern used by apps/api IdentityService._EMAIL_RE.
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TOTP_CODE_RE = /^\d{6}$/;

/**
 * IAM-01 password rule: 12 to 128 characters and NO composition rules.
 * Password is never trimmed. Returns an error message or null when valid.
 */
export function validatePasswordRule(password: string): string | null {
  if (
    password.length < MIN_PASSWORD_LENGTH ||
    password.length > MAX_PASSWORD_LENGTH
  ) {
    return messages.errors.passwordLength;
  }
  return null;
}

export const invitePasswordSchema = z
  .object({
    password: z.string(),
    confirmPassword: z.string(),
  })
  .superRefine((values, ctx) => {
    const lengthError = validatePasswordRule(values.password);
    if (lengthError !== null) {
      ctx.addIssue({
        code: "custom",
        path: ["password"],
        message: lengthError,
      });
    }
    if (values.confirmPassword.length === 0) {
      ctx.addIssue({
        code: "custom",
        path: ["confirmPassword"],
        message: messages.errors.confirmPasswordRequired,
      });
    } else if (values.confirmPassword !== values.password) {
      ctx.addIssue({
        code: "custom",
        path: ["confirmPassword"],
        message: messages.errors.passwordMismatch,
      });
    }
  });

export type InvitePasswordFormValues = z.infer<typeof invitePasswordSchema>;

// Same IAM-01 12-128 password rule and confirmation check as invite acceptance.
export const resetConfirmSchema = invitePasswordSchema;
export type ResetConfirmFormValues = InvitePasswordFormValues;

export const resetRequestSchema = z
  .object({
    email: z.string(),
  })
  .superRefine((values, ctx) => {
    const email = values.email.trim();
    if (email.length === 0) {
      ctx.addIssue({
        code: "custom",
        path: ["email"],
        message: messages.errors.emailRequired,
      });
    } else if (email.length > MAX_EMAIL_LENGTH || !EMAIL_RE.test(email)) {
      ctx.addIssue({
        code: "custom",
        path: ["email"],
        message: messages.errors.emailInvalid,
      });
    }
  });

export type ResetRequestFormValues = z.infer<typeof resetRequestSchema>;

export const inviteVerifySchema = z.object({
  code: z.string().regex(TOTP_CODE_RE, messages.errors.codeFormat),
});

export type InviteVerifyFormValues = z.infer<typeof inviteVerifySchema>;

export type SecondFactorMode = "code" | "recovery";

export const signInSchema = z
  .object({
    factorMode: z.enum(["code", "recovery"]),
    email: z.string(),
    password: z.string(),
    code: z.string(),
    recoveryCode: z.string(),
  })
  .superRefine((values, ctx) => {
    const email = values.email.trim();
    if (email.length === 0) {
      ctx.addIssue({
        code: "custom",
        path: ["email"],
        message: messages.errors.emailRequired,
      });
    } else if (email.length > MAX_EMAIL_LENGTH || !EMAIL_RE.test(email)) {
      ctx.addIssue({
        code: "custom",
        path: ["email"],
        message: messages.errors.emailInvalid,
      });
    }

    if (values.password.length === 0) {
      ctx.addIssue({
        code: "custom",
        path: ["password"],
        message: messages.errors.signInPasswordRequired,
      });
    } else if (values.password.length > SIGN_IN_MAX_PASSWORD_LENGTH) {
      ctx.addIssue({
        code: "custom",
        path: ["password"],
        message: messages.errors.passwordTooLong,
      });
    }

    if (values.factorMode === "code") {
      if (!TOTP_CODE_RE.test(values.code)) {
        ctx.addIssue({
          code: "custom",
          path: ["code"],
          message: messages.errors.codeFormat,
        });
      }
    } else if (values.recoveryCode.trim().length === 0) {
      ctx.addIssue({
        code: "custom",
        path: ["recoveryCode"],
        message: messages.errors.recoveryCodeRequired,
      });
    } else if (values.recoveryCode.trim().length > MAX_RECOVERY_CODE_LENGTH) {
      ctx.addIssue({
        code: "custom",
        path: ["recoveryCode"],
        message: messages.errors.recoveryCodeTooLong,
      });
    }
  });

export type SignInFormValues = z.infer<typeof signInSchema>;

/**
 * Pure builder that guarantees exactly one of `code` or `recovery_code`
 * is present in the payload (matches SignInRequest `extra="forbid"` validator).
 */
export function buildSignInPayload(values: SignInFormValues): SignInRequest {
  const base = {
    email: values.email.trim(),
    password: values.password,
  };
  if (values.factorMode === "recovery") {
    return { ...base, recovery_code: values.recoveryCode.trim() };
  }
  return { ...base, code: values.code };
}
