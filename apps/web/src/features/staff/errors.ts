import { ApiError, NetworkError } from "@/lib/api";
import { messages } from "@/lib/messages";

export interface FailurePresentation {
  summaryLines: string[];
  fieldMessages: Record<string, string>;
  requestId: string | null;
  tokenInvalidMessage: string | null;
  retryAtIso: string | null;
  retryAtLocal: string | null;
}

export const EMPTY_FAILURE: FailurePresentation = {
  summaryLines: [],
  fieldMessages: {},
  requestId: null,
  tokenInvalidMessage: null,
  retryAtIso: null,
  retryAtLocal: null,
};

export function formatLocalRetryAt(iso: string): string | null {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return null;
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
}

/**
 * Converts API/network failures into safe display text. Server-provided
 * `message` and `fields` strings are safe class constants (errors.py, onboarding.py)
 * and never echo user input; `request_id` is shown for traceability (design.md s7).
 */
export function presentFailure(
  error: unknown,
  knownFieldNames: ReadonlyArray<string>,
  fieldNameMap: Readonly<Record<string, string>> = {},
): FailurePresentation {
  const result: FailurePresentation = {
    summaryLines: [],
    fieldMessages: {},
    requestId: null,
    tokenInvalidMessage: null,
    retryAtIso: null,
    retryAtLocal: null,
  };

  if (error instanceof NetworkError) {
    result.summaryLines = [messages.errors.network];
    return result;
  }

  if (!(error instanceof ApiError)) {
    result.summaryLines = [messages.errors.unexpected];
    return result;
  }

  result.requestId = error.requestId;
  const fields = error.fields ?? {};
  const tokenFieldMessage = fields.token;
  if (typeof tokenFieldMessage === "string" && tokenFieldMessage !== "") {
    result.tokenInvalidMessage = tokenFieldMessage;
  }

  if (error.status === 429) {
    const retryAtRaw = fields.retry_at;
    const retryAtLocal =
      typeof retryAtRaw === "string" ? formatLocalRetryAt(retryAtRaw) : null;
    if (retryAtLocal !== null && typeof retryAtRaw === "string") {
      result.retryAtIso = retryAtRaw;
      result.retryAtLocal = retryAtLocal;
      result.summaryLines = [
        error.message,
        `${messages.signIn.lockedHelp} ${messages.signIn.tryAgainAtLabel} ${retryAtLocal}`,
      ];
    } else {
      result.summaryLines = [error.message, messages.signIn.rateLimitHelp];
    }
  } else {
    result.summaryLines = [error.message];
  }

  const known = new Set(knownFieldNames);
  for (const [rawKey, value] of Object.entries(fields)) {
    if (rawKey === "retry_at" && result.retryAtIso !== null) {
      continue;
    }
    if (rawKey === "token" && result.tokenInvalidMessage !== null) {
      // Shown as the invalid-link message (no form rendered).
      continue;
    }
    const mappedKey = fieldNameMap[rawKey] ?? rawKey;
    if (known.has(mappedKey)) {
      result.fieldMessages[mappedKey] = value;
    } else {
      result.summaryLines.push(value);
    }
  }

  return result;
}
