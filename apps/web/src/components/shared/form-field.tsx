"use client";

import type { ReactNode } from "react";

import { Label } from "@/components/ui/label";
import { messages } from "@/lib/messages";

export interface FormFieldControlProps {
  id: string;
  "aria-describedby"?: string;
  "aria-invalid"?: boolean;
}

interface FormFieldProps {
  id: string;
  label: string;
  required?: boolean;
  hint?: string;
  error?: string;
  children: (props: FormFieldControlProps) => ReactNode;
}

/**
 * design.md section 5 `FormField`: label, hint, and error linked for screen readers.
 * Required fields are marked in words (design.md section 6), never by colour alone.
 */
export function FormField({
  id,
  label,
  required = true,
  hint,
  error,
  children,
}: FormFieldProps) {
  const hintId = `${id}-hint`;
  const errorId = `${id}-error`;
  const describedBy = [hint ? hintId : undefined, error ? errorId : undefined]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="w-full">
      <Label htmlFor={id}>
        {label}
        {required ? (
          <span className="ml-1 font-normal text-muted-foreground">
            {messages.common.requiredWord}
          </span>
        ) : null}
      </Label>
      {hint ? (
        <p id={hintId} className="mt-1 text-sm leading-5 text-muted-foreground">
          {hint}
        </p>
      ) : null}
      <div className="mt-2">
        {children({
          id,
          ...(describedBy !== "" ? { "aria-describedby": describedBy } : {}),
          ...(error ? { "aria-invalid": true } : {}),
        })}
      </div>
      {error ? (
        <p
          id={errorId}
          className="mt-2 text-sm leading-5 font-medium text-danger"
        >
          {error}
        </p>
      ) : null}
    </div>
  );
}
