import { describe, expect, it } from "vitest";

import { messages } from "@/lib/messages";
import {
  MAX_PASSWORD_LENGTH,
  MIN_PASSWORD_LENGTH,
  invitePasswordSchema,
  validatePasswordRule,
} from "@/features/staff/schemas";

describe("IAM-01 password rules (12-128 chars, no composition rules)", () => {
  it("rejects passwords under 12 characters", () => {
    expect(validatePasswordRule("a".repeat(MIN_PASSWORD_LENGTH - 1))).toBe(
      messages.errors.passwordLength,
    );
  });

  it("accepts exactly 12 characters", () => {
    expect(validatePasswordRule("a".repeat(MIN_PASSWORD_LENGTH))).toBeNull();
  });

  it("accepts exactly 128 characters", () => {
    expect(validatePasswordRule("b".repeat(MAX_PASSWORD_LENGTH))).toBeNull();
  });

  it("rejects 129 characters and longer", () => {
    expect(validatePasswordRule("b".repeat(MAX_PASSWORD_LENGTH + 1))).toBe(
      messages.errors.passwordLength,
    );
  });

  it.each([
    ["all lowercase letters", "a".repeat(20)],
    ["all digits", "1234567890123456"],
    ["only spaces", " ".repeat(16)],
    ["symbols only", "!@#%^&*".repeat(3)],
    ["trailing/leading spaces kept verbatim", ` ${"x".repeat(10)} `],
  ])("allows %s without composition rules", (_label, password) => {
    expect(password.length).toBeGreaterThanOrEqual(12);
    expect(password.length).toBeLessThanOrEqual(128);
    expect(validatePasswordRule(password)).toBeNull();
  });

  it("schema reports password length on `password` path and mismatch on `confirmPassword`", () => {
    const result = invitePasswordSchema.safeParse({
      password: "short",
      confirmPassword: "different-value",
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      const byPath = Object.fromEntries(
        result.error.issues.map((issue) => [
          String(issue.path[0]),
          issue.message,
        ]),
      );
      expect(byPath.password).toBe(messages.errors.passwordLength);
      expect(byPath.confirmPassword).toBe(messages.errors.passwordMismatch);
    }
  });

  it("schema passes when password is 12-128 and confirmation matches", () => {
    const password = "all lowercase passphrase";
    const result = invitePasswordSchema.safeParse({
      password,
      confirmPassword: password,
    });
    expect(result.success).toBe(true);
  });
});
