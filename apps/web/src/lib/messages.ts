/**
 * Single source of UI text so Urdu translations can be added later (design.md section 10).
 * Never place user-facing text literals directly in components or routes.
 */
export const messages = {
  meta: {
    title: "MediFlow",
    description: "MediFlow clinic and hospital management",
  },
  common: {
    appName: "MediFlow",
    requiredWord: "(required)",
    requestIdLabel: "Request ID:",
    errorSummaryTitle: "Please check the following",
    redirecting: "Opening sign in...",
  },
  errors: {
    network:
      "Unable to reach the server. Check your connection and try again. Your entries are kept on this page.",
    unexpected:
      "Something went wrong. Please try again. Your entries are kept on this page.",
    httpFallback: (status: number) =>
      `The request could not be completed (HTTP ${status}). Please try again.`,
    passwordLength: "Password must be between 12 and 128 characters.",
    passwordMismatch: "Passwords do not match.",
    confirmPasswordRequired: "Confirm your password.",
    emailRequired: "Enter your email address.",
    emailInvalid: "Enter a valid email address.",
    signInPasswordRequired: "Enter your password.",
    passwordTooLong: "Password must be 256 characters or fewer.",
    codeFormat: "Enter the 6-digit code from your authenticator app.",
    recoveryCodeRequired: "Enter one of your recovery codes.",
    recoveryCodeTooLong: "Recovery codes must be 64 characters or fewer.",
    sessionLoadFailed:
      "We could not confirm your session. Check your connection and try again.",
  },
  invite: {
    title: "Accept your staff invite",
    subtitle:
      "Set a password, connect an authenticator app, and save your recovery codes.",
    stepsAriaLabel: "Invite acceptance steps",
    stepCounter: (current: number, total: number) =>
      `Step ${current} of ${total}`,
    stepNames: {
      password: "Password",
      authenticator: "Authenticator",
      recovery: "Recovery codes",
    },
    invalidLinkTitle: "Invite link unavailable",
    missingTokenMessage:
      "This invite link is missing its token or is incomplete. Ask your administrator to send you a new invite link.",
    invalidLinkHelp:
      "Ask your administrator for a new staff invite if you need one.",
    passwordTitle: "Create your password",
    passwordDescription:
      "This password protects access to patient and clinic records.",
    passwordLabel: "Password",
    passwordHint:
      "Use 12 to 128 characters. Letters, numbers, spaces and symbols in any combination are allowed; there are no composition rules.",
    confirmPasswordLabel: "Confirm password",
    continueButton: "Continue",
    continuingButton: "Setting password...",
    totpTitle: "Set up your authenticator app",
    totpDescription:
      "Scan the QR code with an authenticator app such as Google Authenticator, Microsoft Authenticator or Aegis, then enter the 6-digit code it shows.",
    qrLabel: "QR code for your authenticator app",
    manualSecretLabel:
      "Cannot scan? Enter this setup key in your authenticator app",
    manualSecretHint:
      "Keep this key private. It links your authenticator app to your account.",
    codeLabel: "6-digit verification code",
    codeHint: "Enter the current 6-digit code shown in your authenticator app.",
    verifyButton: "Verify authenticator",
    verifyingButton: "Verifying code...",
    recoveryTitle: "Save your recovery codes",
    recoveryDescription:
      "These 10 single-use codes are shown only once. Use one with your password if you cannot use your authenticator app. They will not be shown again.",
    recoveryListLabel: "Your 10 recovery codes",
    copyButton: "Copy codes",
    printButton: "Print codes",
    copySuccess: "Recovery codes copied. Paste them somewhere safe.",
    copyFailed:
      "Automatic copy is unavailable in this browser. Select the codes above to copy them, or use Print codes.",
    savedLabel: "I have saved my recovery codes in a safe place.",
    goToSignInButton: "Continue to sign in",
    printTitle: "MediFlow staff recovery codes",
    printWarning:
      "Keep this page private. Each code can be used once to sign in.",
  },
  signIn: {
    title: "Staff sign in",
    subtitle: "Sign in with your work email, password and verification code.",
    emailLabel: "Email address",
    passwordLabel: "Password",
    codeLabel: "6-digit authenticator code",
    codeHint: "Enter the current 6-digit code from your authenticator app.",
    recoveryLabel: "Recovery code",
    recoveryHint:
      "Enter one unused recovery code. It cannot be used again after this sign in.",
    useRecoveryButton: "Use a recovery code instead",
    useCodeButton: "Use an authenticator code instead",
    submitButton: "Sign in",
    submittingButton: "Signing in...",
    lockedHelp:
      "Your account is temporarily locked after repeated failed attempts.",
    tryAgainAtLabel: "You can try again at (local time):",
    rateLimitHelp: "Please wait a few minutes before trying again.",
    forgotPasswordLink: "Forgot password?",
  },
  reset: {
    loading: "Loading password reset...",
    requestTitle: "Reset your password",
    requestDescription:
      "Enter your work email address and we will send you a reset link if you have an active staff account.",
    emailLabel: "Email address",
    requestButton: "Send reset link",
    requestingButton: "Sending reset link...",
    requestSentTitle: "Check your email",
    requestSentMessage:
      "If this email belongs to an active staff account, a reset link has been sent. It is valid for 30 minutes.",
    backToSignInLink: "Back to sign in",
    confirmTitle: "Choose a new password",
    confirmDescription:
      "Use 12 to 128 characters. Resetting your password signs you out of all active sessions.",
    passwordLabel: "Password",
    passwordHint:
      "Use 12 to 128 characters. Letters, numbers, spaces and symbols in any combination are allowed; there are no composition rules.",
    confirmPasswordLabel: "Confirm password",
    confirmButton: "Set new password",
    confirmingButton: "Setting new password...",
    invalidLinkTitle: "Reset link unavailable",
    invalidLinkHelp:
      "This link may have expired, already been used or been replaced. Request a new reset link to continue.",
    requestNewLink: "Request a new reset link",
    successTitle: "Password reset complete",
    successMessage:
      "Your password has been reset. Sign in with your new password and your authenticator app or a recovery code.",
    signInLink: "Go to sign in",
  },
  staffHome: {
    title: "Staff session",
    checking: "Checking your session...",
    signedInAsLabel: "Signed in as",
    signOutButton: "Sign out",
    signingOutButton: "Signing out...",
    errorTitle: "Session check failed",
    retryButton: "Try again",
  },
  health: {
    brand: "MediFlow",
    title: "Local setup health",
    description:
      "This page checks the API health endpoint and reports MySQL and Redis status.",
    loading: "Checking API health...",
    failedTitle: "Health check failed",
    failureHint:
      "Confirm the API is running and reachable through the Next.js /api rewrite.",
    resultLabel: "health result",
    overallStatus: "Overall status",
    mysql: "MySQL",
    redis: "Redis",
    ok: "OK",
    degraded: "Degraded",
    unavailable: "Unavailable",
    unableToReach: "Unable to reach the API.",
    requestFailed: (status: number) => `Health request failed (${status})`,
  },
} as const;

export type Messages = typeof messages;
