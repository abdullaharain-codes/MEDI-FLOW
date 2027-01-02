"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Controller, useForm, useWatch } from "react-hook-form";
import { useRouter } from "next/navigation";

import { signIn } from "@/lib/api";
import { messages } from "@/lib/messages";
import { createZodResolver } from "@/lib/zod-resolver";
import { AuthShell } from "@/components/shared/auth-shell";
import { ErrorSummary } from "@/components/shared/error-summary";
import { FormField } from "@/components/shared/form-field";
import { Button } from "@/components/ui/button";
import { CardContent, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  EMPTY_FAILURE,
  presentFailure,
  type FailurePresentation,
} from "@/features/staff/errors";
import {
  buildSignInPayload,
  signInSchema,
  type SignInFormValues,
} from "@/features/staff/schemas";

const FIELD_DOM_IDS: Record<keyof SignInFormValues, string> = {
  factorMode: "signin-factor-mode",
  email: "signin-email",
  password: "signin-password",
  code: "signin-code",
  recoveryCode: "signin-recovery-code",
};

export function SignInForm() {
  const router = useRouter();
  const {
    control,
    register,
    handleSubmit,
    setValue,
    setError,
    clearErrors,
    formState: { errors, isSubmitting },
  } = useForm<SignInFormValues>({
    resolver: createZodResolver<SignInFormValues>(signInSchema),
    mode: "onBlur",
    defaultValues: {
      factorMode: "code",
      email: "",
      password: "",
      code: "",
      recoveryCode: "",
    },
  });

  const factorMode = useWatch({ control, name: "factorMode" });
  const [failure, setFailure] = useState<FailurePresentation | null>(null);
  const summaryRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (failure !== null) {
      summaryRef.current?.focus();
    }
  }, [failure]);

  const onValid = async (values: SignInFormValues) => {
    setFailure(null);
    clearErrors();
    try {
      await signIn(buildSignInPayload(values));
      router.push("/staff");
    } catch (error) {
      const activeFields: ReadonlyArray<keyof SignInFormValues> =
        values.factorMode === "recovery"
          ? ["email", "password", "recoveryCode"]
          : ["email", "password", "code"];
      const presentation = presentFailure(error, activeFields, {
        recovery_code: "recoveryCode",
      });
      for (const [name, message] of Object.entries(
        presentation.fieldMessages,
      )) {
        if (
          name === "email" ||
          name === "password" ||
          name === "code" ||
          name === "recoveryCode"
        ) {
          setError(name, { type: "server", message });
        }
      }
      setFailure(presentation);
    }
  };

  const summaryFieldErrors = Object.entries(FIELD_DOM_IDS).flatMap(
    ([name, id]) => {
      if (name === "factorMode") {
        return [];
      }
      const entry = (errors as Record<string, unknown>)[name];
      if (
        typeof entry !== "object" ||
        entry === null ||
        !("message" in entry)
      ) {
        return [];
      }
      const message = (entry as { message?: unknown }).message;
      return typeof message === "string" && message !== ""
        ? [{ fieldId: id, message }]
        : [];
    },
  );

  const switchFactorMode = (next: "code" | "recovery") => {
    setValue("factorMode", next, { shouldValidate: false });
    clearErrors(["code", "recoveryCode"]);
    setFailure(null);
  };

  return (
    <AuthShell>
      <CardContent>
        <CardTitle>{messages.signIn.title}</CardTitle>
        <CardDescription className="mt-2">
          {messages.signIn.subtitle}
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
            fieldErrors={failure !== null ? summaryFieldErrors : []}
            requestId={failure?.requestId}
          />

          <div className="space-y-4">
            <FormField
              id="signin-email"
              label={messages.signIn.emailLabel}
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

            <div>
              <FormField
                id="signin-password"
                label={messages.signIn.passwordLabel}
                error={errors.password?.message}
              >
                {(fieldProps) => (
                  <Input
                    {...register("password")}
                    id={fieldProps.id}
                    type="password"
                    autoComplete="current-password"
                    aria-describedby={fieldProps["aria-describedby"]}
                    aria-invalid={fieldProps["aria-invalid"]}
                  />
                )}
              </FormField>
              <div className="mt-1 flex justify-end">
                <Link
                  href="/staff/reset-password"
                  className="inline-flex min-h-11 items-center text-sm leading-5 font-medium text-primary underline underline-offset-4 hover:text-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                >
                  {messages.signIn.forgotPasswordLink}
                </Link>
              </div>
            </div>

            {factorMode === "code" ? (
              <div>
                <FormField
                  id="signin-code"
                  label={messages.signIn.codeLabel}
                  hint={messages.signIn.codeHint}
                  error={errors.code?.message}
                >
                  {(fieldProps) => (
                    <Controller
                      name="code"
                      control={control}
                      render={({ field }) => (
                        <Input
                          ref={field.ref}
                          id={fieldProps.id}
                          name={field.name}
                          type="text"
                          inputMode="numeric"
                          autoComplete="one-time-code"
                          maxLength={6}
                          value={field.value}
                          onBlur={field.onBlur}
                          onChange={(event) => {
                            field.onChange(
                              event.target.value.replace(/\D/g, "").slice(0, 6),
                            );
                          }}
                          aria-describedby={fieldProps["aria-describedby"]}
                          aria-invalid={fieldProps["aria-invalid"]}
                          className="font-mono tracking-widest"
                        />
                      )}
                    />
                  )}
                </FormField>
                <Button
                  type="button"
                  variant="link"
                  className="mt-2 px-0 text-sm leading-5"
                  onClick={() => switchFactorMode("recovery")}
                >
                  {messages.signIn.useRecoveryButton}
                </Button>
              </div>
            ) : (
              <div>
                <FormField
                  id="signin-recovery-code"
                  label={messages.signIn.recoveryLabel}
                  hint={messages.signIn.recoveryHint}
                  error={errors.recoveryCode?.message}
                >
                  {(fieldProps) => (
                    <Controller
                      name="recoveryCode"
                      control={control}
                      render={({ field }) => (
                        <Input
                          ref={field.ref}
                          id={fieldProps.id}
                          name={field.name}
                          type="text"
                          autoComplete="off"
                          maxLength={64}
                          value={field.value}
                          onBlur={field.onBlur}
                          onChange={field.onChange}
                          aria-describedby={fieldProps["aria-describedby"]}
                          aria-invalid={fieldProps["aria-invalid"]}
                          className="font-mono"
                        />
                      )}
                    />
                  )}
                </FormField>
                <Button
                  type="button"
                  variant="link"
                  className="mt-2 px-0 text-sm leading-5"
                  onClick={() => switchFactorMode("code")}
                >
                  {messages.signIn.useCodeButton}
                </Button>
              </div>
            )}
          </div>

          <Button
            type="submit"
            size="full"
            disabled={isSubmitting}
            className="mt-6"
          >
            {isSubmitting
              ? messages.signIn.submittingButton
              : messages.signIn.submitButton}
          </Button>
        </form>
      </CardContent>
    </AuthShell>
  );
}
