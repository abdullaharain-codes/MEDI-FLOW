"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useForm } from "react-hook-form";

import { confirmPasswordReset, requestPasswordReset } from "@/lib/api";
import { messages } from "@/lib/messages";
import { cn } from "@/lib/utils";
import { createZodResolver } from "@/lib/zod-resolver";
import { AuthShell } from "@/components/shared/auth-shell";
import { ErrorSummary } from "@/components/shared/error-summary";
import { FormField } from "@/components/shared/form-field";
import { Button, buttonVariants } from "@/components/ui/button";
import { CardContent, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  EMPTY_FAILURE,
  presentFailure,
  type FailurePresentation,
} from "@/features/staff/errors";
import {
  resetConfirmSchema,
  resetRequestSchema,
  type ResetConfirmFormValues,
  type ResetRequestFormValues,
} from "@/features/staff/schemas";
import { useUrlToken } from "@/features/staff/use-url-token";

type ConfirmStepState =
  | { kind: "password" }
  | { kind: "invalid"; message: string }
  | { kind: "done" };

function useFocusOnError(failure: FailurePresentation | null) {
  const summaryRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (failure !== null) {
      summaryRef.current?.focus();
    }
  }, [failure]);
  return summaryRef;
}

function requestResetFormLinks(formErrors: object) {
  const entry = (formErrors as Record<string, unknown>).email;
  if (typeof entry === "object" && entry !== null && "message" in entry) {
    const message = (entry as { message?: unknown }).message;
    if (typeof message === "string" && message !== "") {
      return [{ fieldId: "reset-email", message }];
    }
  }
  return [];
}

function confirmResetFormLinks(formErrors: object) {
  const errorMap = formErrors as Record<string, unknown>;
  const links: Array<{ fieldId: string; message: string }> = [];
  const order = [
    { name: "password", id: "reset-password" },
    { name: "confirmPassword", id: "reset-confirm-password" },
  ];
  for (const item of order) {
    const entry = errorMap[item.name];
    if (
      typeof entry === "object" &&
      entry !== null &&
      "message" in entry
    ) {
      const message = (entry as { message?: unknown }).message;
      if (typeof message === "string" && message !== "") {
        links.push({ fieldId: item.id, message });
      }
    }
  }
  return links;
}

export function RequestResetForm() {
  const {
    register,
    handleSubmit,
    setError,
    clearErrors,
    formState: { errors, isSubmitting },
  } = useForm<ResetRequestFormValues>({
    resolver: createZodResolver<ResetRequestFormValues>(resetRequestSchema),
    mode: "onBlur",
    defaultValues: { email: "" },
  });
  const [sent, setSent] = useState(false);
  const [failure, setFailure] = useState<FailurePresentation | null>(null);
  const summaryRef = useFocusOnError(failure);

  const onValid = async (values: ResetRequestFormValues) => {
    setFailure(null);
    clearErrors();
    try {
      await requestPasswordReset({ email: values.email.trim() });
      // Anti-enumeration (IAM-06): 200 {} always shows the same message,
      // whether the email belongs to an active account or was rate-limited.
      setSent(true);
    } catch (error) {
      const presentation = presentFailure(error, ["email"]);
      if (presentation.fieldMessages.email !== undefined) {
        setError("email", {
          type: "server",
          message: presentation.fieldMessages.email,
        });
      }
      setFailure(presentation);
    }
  };

  if (sent) {
    return (
      <CardContent>
        <CardTitle>{messages.reset.requestSentTitle}</CardTitle>
        <p role="status" className="mt-4 text-base leading-6 text-foreground">
          {messages.reset.requestSentMessage}
        </p>
        <p className="mt-4">
          <Link
            href="/staff/sign-in"
            className="inline-flex min-h-11 items-center text-base font-medium text-primary underline underline-offset-4 hover:text-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
          >
            {messages.reset.backToSignInLink}
          </Link>
        </p>
      </CardContent>
    );
  }

  return (
    <CardContent>
      <CardTitle>{messages.reset.requestTitle}</CardTitle>
      <CardDescription className="mt-2">
        {messages.reset.requestDescription}
      </CardDescription>

      <form
        method="post"
        className="mt-6"
        noValidate
        onSubmit={(event) => {
          void handleSubmit(onValid, () => setFailure({ ...EMPTY_FAILURE }))(
            event,
          );
        }}
      >
        <ErrorSummary
          ref={summaryRef}
          summaryMessages={failure?.summaryLines ?? []}
          fieldErrors={failure !== null ? requestResetFormLinks(errors) : []}
          requestId={failure?.requestId}
        />

        <FormField
          id="reset-email"
          label={messages.reset.emailLabel}
          error={errors.email?.message}
        >
          {(fieldProps) => (
            <Input
              {...register("email")}
              id={fieldProps.id}
              type="email"
              inputMode="email"
              autoComplete="username"
              aria-describedby={fieldProps["aria-describedby"]}
              aria-invalid={fieldProps["aria-invalid"]}
            />
          )}
        </FormField>

        <Button
          type="submit"
          size="full"
          disabled={isSubmitting}
          className="mt-6"
        >
          {isSubmitting
            ? messages.reset.requestingButton
            : messages.reset.requestButton}
        </Button>

        <p className="mt-2 text-center">
          <Link
            href="/staff/sign-in"
            className="inline-flex min-h-11 items-center text-sm font-medium text-primary underline underline-offset-4 hover:text-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
          >
            {messages.reset.backToSignInLink}
          </Link>
        </p>
      </form>
    </CardContent>
  );
}

export function ConfirmResetForm({
  token,
  onTokenInvalid,
  onSuccess,
}: {
  token: string;
  onTokenInvalid: (message: string) => void;
  onSuccess: () => void;
}) {
  const {
    register,
    handleSubmit,
    setError,
    clearErrors,
    formState: { errors, isSubmitting },
  } = useForm<ResetConfirmFormValues>({
    resolver: createZodResolver<ResetConfirmFormValues>(resetConfirmSchema),
    mode: "onBlur",
    defaultValues: { password: "", confirmPassword: "" },
  });
  const [failure, setFailure] = useState<FailurePresentation | null>(null);
  const summaryRef = useFocusOnError(failure);

  const onValid = async (values: ResetConfirmFormValues) => {
    setFailure(null);
    clearErrors();
    try {
      await confirmPasswordReset({ token, password: values.password });
      onSuccess();
    } catch (error) {
      const presentation = presentFailure(error, ["password"]);
      if (presentation.tokenInvalidMessage !== null) {
        onTokenInvalid(presentation.tokenInvalidMessage);
        return;
      }
      if (presentation.fieldMessages.password !== undefined) {
        setError("password", {
          type: "server",
          message: presentation.fieldMessages.password,
        });
      }
      setFailure(presentation);
    }
  };

  return (
    <CardContent>
      <CardTitle>{messages.reset.confirmTitle}</CardTitle>
      <CardDescription className="mt-2">
        {messages.reset.confirmDescription}
      </CardDescription>

      <form
        method="post"
        className="mt-6"
        noValidate
        onSubmit={(event) => {
          void handleSubmit(onValid, () => setFailure({ ...EMPTY_FAILURE }))(
            event,
          );
        }}
      >
        <ErrorSummary
          ref={summaryRef}
          summaryMessages={failure?.summaryLines ?? []}
          fieldErrors={failure !== null ? confirmResetFormLinks(errors) : []}
          requestId={failure?.requestId}
        />

        <div className="space-y-4">
          <FormField
            id="reset-password"
            label={messages.reset.passwordLabel}
            hint={messages.reset.passwordHint}
            error={errors.password?.message}
          >
            {(fieldProps) => (
              <Input
                {...register("password")}
                id={fieldProps.id}
                type="password"
                autoComplete="new-password"
                aria-describedby={fieldProps["aria-describedby"]}
                aria-invalid={fieldProps["aria-invalid"]}
              />
            )}
          </FormField>

          <FormField
            id="reset-confirm-password"
            label={messages.reset.confirmPasswordLabel}
            error={errors.confirmPassword?.message}
          >
            {(fieldProps) => (
              <Input
                {...register("confirmPassword")}
                id={fieldProps.id}
                type="password"
                autoComplete="new-password"
                aria-describedby={fieldProps["aria-describedby"]}
                aria-invalid={fieldProps["aria-invalid"]}
              />
            )}
          </FormField>
        </div>

        <Button
          type="submit"
          size="full"
          disabled={isSubmitting}
          className="mt-6"
        >
          {isSubmitting
            ? messages.reset.confirmingButton
            : messages.reset.confirmButton}
        </Button>
      </form>
    </CardContent>
  );
}

export function ResetPasswordFlow() {
  const tokenSnapshot = useUrlToken();
  const [step, setStep] = useState<ConfirmStepState>({ kind: "password" });
  // Set when user clicks "Request a new reset link" from the invalid-link view:
  // the token is already stripped from the URL, so navigation alone would not
  // remount this component or clear the captured token snapshot.
  const [requestNewLink, setRequestNewLink] = useState(false);

  const token = tokenSnapshot.kind === "client" ? tokenSnapshot.token : null;

  return (
    <AuthShell>
      {tokenSnapshot.kind === "server" ? (
        <CardContent
          role="status"
          className="py-12 text-sm leading-5 text-muted-foreground"
        >
          <div className="animate-pulse space-y-3" aria-hidden="true">
            <div className="h-6 w-2/3 rounded bg-slate-200" />
            <div className="h-11 w-full rounded bg-slate-200" />
            <div className="h-11 w-full rounded bg-slate-200" />
          </div>
          <span className="sr-only">{messages.reset.loading}</span>
        </CardContent>
      ) : null}

      {tokenSnapshot.kind === "client" && (token === null || requestNewLink) ? (
        <RequestResetForm />
      ) : null}

      {token !== null && !requestNewLink && step.kind === "invalid" ? (
        <CardContent>
          <CardTitle>{messages.reset.invalidLinkTitle}</CardTitle>
          <p role="alert" className="mt-4 text-base leading-6 text-danger">
            {step.message}
          </p>
          <p className="mt-3 text-sm leading-5 text-muted-foreground">
            {messages.reset.invalidLinkHelp}
          </p>
          <div className="mt-6">
            <Link
              href="/staff/reset-password"
              onClick={() => setRequestNewLink(true)}
              className={cn(buttonVariants({ size: "full" }))}
            >
              {messages.reset.requestNewLink}
            </Link>
          </div>
        </CardContent>
      ) : null}

      {token !== null && !requestNewLink && step.kind === "password" ? (
        <ConfirmResetForm
          token={token}
          onTokenInvalid={(message) => setStep({ kind: "invalid", message })}
          onSuccess={() => setStep({ kind: "done" })}
        />
      ) : null}

      {token !== null && !requestNewLink && step.kind === "done" ? (
        <CardContent>
          <CardTitle>{messages.reset.successTitle}</CardTitle>
          <p role="status" className="mt-4 text-base leading-6 text-foreground">
            {messages.reset.successMessage}
          </p>
          <div className="mt-6">
            <Link
              href="/staff/sign-in"
              className={cn(buttonVariants({ size: "full" }))}
            >
              {messages.reset.signInLink}
            </Link>
          </div>
        </CardContent>
      ) : null}
    </AuthShell>
  );
}
