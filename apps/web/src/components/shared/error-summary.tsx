"use client";

import type { Ref } from "react";

import { messages } from "@/lib/messages";

export interface ErrorSummaryProps {
  ref?: Ref<HTMLDivElement>;
  title?: string;
  summaryMessages?: ReadonlyArray<string>;
  fieldErrors?: ReadonlyArray<{ fieldId: string; message: string }>;
  requestId?: string | null;
}

/**
 * Single announced error summary (role="alert") with links to invalid fields.
 * Inline field errors remain linked through aria-describedby without duplicating
 * live-region announcements.
 */
export function ErrorSummary({
  ref,
  title = messages.common.errorSummaryTitle,
  summaryMessages: lines = [],
  fieldErrors = [],
  requestId,
}: ErrorSummaryProps) {
  if (lines.length === 0 && fieldErrors.length === 0) {
    return null;
  }

  return (
    <div
      ref={ref}
      role="alert"
      tabIndex={-1}
      className="mb-6 rounded-control border border-danger bg-red-50 p-4 text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-danger"
    >
      <p className="text-base leading-6 font-semibold text-danger">{title}</p>
      {lines.length > 0 ? (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-5">
          {lines.map((line, index) => (
            <li key={`${index}-${line}`}>{line}</li>
          ))}
        </ul>
      ) : null}
      {fieldErrors.length > 0 ? (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-5">
          {fieldErrors.map(({ fieldId, message }) => (
            <li key={fieldId}>
              <a
                href={`#${fieldId}`}
                className="font-medium text-primary underline underline-offset-2 hover:text-primary-hover"
              >
                {message}
              </a>
            </li>
          ))}
        </ul>
      ) : null}
      {requestId ? (
        <p className="mt-3 text-xs leading-4 font-medium text-muted-foreground">
          {messages.common.requestIdLabel}{" "}
          <span className="font-mono">{requestId}</span>
        </p>
      ) : null}
    </div>
  );
}
