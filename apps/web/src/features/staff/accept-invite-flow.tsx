"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { Controller, useForm } from "react-hook-form";
import { QRCodeSVG } from "qrcode.react";
import { useRouter } from "next/navigation";

import { acceptInvite, verifyInvite } from "@/lib/api";
import { messages } from "@/lib/messages";
import { createZodResolver } from "@/lib/zod-resolver";
import { AuthShell } from "@/components/shared/auth-shell";
import { ErrorSummary } from "@/components/shared/error-summary";
import { FormField } from "@/components/shared/form-field";
import { Button } from "@/components/ui/button";
import { CardContent, CardDescription, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  EMPTY_FAILURE,
  presentFailure,
  type FailurePresentation,
} from "@/features/staff/errors";
import {
  invitePasswordSchema,
  inviteVerifySchema,
  type InvitePasswordFormValues,
  type InviteVerifyFormValues,
} from "@/features/staff/schemas";

type InviteStepState =
  | { kind: "password" }
  | { kind: "invalid"; message: string }
  | { kind: "totp"; secret: string; otpauthUri: string }
  | { kind: "recovery"; codes: string[] }
  | { kind: "done" };

type TokenSnapshot =
  { kind: "server" } | { kind: "client"; token: string | null };

const SERVER_TOKEN_SNAPSHOT: TokenSnapshot = { kind: "server" };

function subscribeToLocationChanges(): () => void {
  // Token is read once per mount; history.replaceState does not change route content.
  return () => {};
}

function getServerTokenSnapshot(): TokenSnapshot {
  return SERVER_TOKEN_SNAPSHOT;
}

function StepIndicator({ current }: { current: 1 | 2 | 3 }) {
  const steps = [
    { number: 1, label: messages.invite.stepNames.password },
    { number: 2, label: messages.invite.stepNames.authenticator },
    { number: 3, label: messages.invite.stepNames.recovery },
  ];

  return (
    <nav aria-label={messages.invite.stepsAriaLabel} className="print:hidden">
      <p className="text-xs leading-4 font-medium text-muted-foreground">
        {messages.invite.stepCounter(current, 3)}
      </p>
      <ol className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs leading-4 font-medium">
        {steps.map((step) => (
          <li
            key={step.number}
            aria-current={step.number === current ? "step" : undefined}
            className={
              step.number === current
                ? "font-semibold text-primary"
                : "text-muted-foreground"
            }
          >
            {step.label}
          </li>
        ))}
      </ol>
    </nav>
  );
}

function fieldLinks(
  formErrors: object,
  order: ReadonlyArray<{ name: string; id: string }>,
): Array<{ fieldId: string; message: string }> {
  const errorMap = formErrors as Record<string, unknown>;
  const links: Array<{ fieldId: string; message: string }> = [];
  for (const entry of order) {
    const entryValue = errorMap[entry.name];
    if (
      typeof entryValue === "object" &&
      entryValue !== null &&
      "message" in entryValue
    ) {
      const message = (entryValue as { message?: unknown }).message;
      if (typeof message === "string" && message !== "") {
        links.push({ fieldId: entry.id, message });
      }
    }
  }
  return links;
}

function useFocusOnError(failure: FailurePresentation | null) {
  const summaryRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (failure !== null) {
      summaryRef.current?.focus();
    }
  }, [failure]);
  return summaryRef;
}

interface PasswordStepProps {
  token: string;
  onAccepted: (enrollment: { secret: string; otpauthUri: string }) => void;
  onTokenInvalid: (message: string) => void;
}

function PasswordStep({
  token,
  onAccepted,
  onTokenInvalid,
}: PasswordStepProps) {
  const {
    register,
    handleSubmit,
    setError,
    clearErrors,
    formState: { errors, isSubmitting },
  } = useForm<InvitePasswordFormValues>({
    resolver: createZodResolver<InvitePasswordFormValues>(invitePasswordSchema),
    mode: "onBlur",
    defaultValues: { password: "", confirmPassword: "" },
  });
  const [failure, setFailure] = useState<FailurePresentation | null>(null);
  const summaryRef = useFocusOnError(failure);

  const onValid = async (values: InvitePasswordFormValues) => {
    if (token === "") {
      onTokenInvalid(messages.invite.missingTokenMessage);
      return;
    }
    setFailure(null);
    clearErrors();
    try {
      const result = await acceptInvite({ token, password: values.password });
      onAccepted({ secret: result.secret, otpauthUri: result.otpauth_uri });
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

  const links = fieldLinks(errors, [
    { name: "password", id: "invite-password" },
    { name: "confirmPassword", id: "invite-confirm-password" },
  ]);

  return (
    <CardContent>
      <StepIndicator current={1} />
      <CardTitle className="mt-4">{messages.invite.passwordTitle}</CardTitle>
      <CardDescription className="mt-2">
        {messages.invite.passwordDescription}
      </CardDescription>

      <form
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
          fieldErrors={failure !== null ? links : []}
          requestId={failure?.requestId}
        />

        <div className="space-y-4">
          <FormField
            id="invite-password"
            label={messages.invite.passwordLabel}
            hint={messages.invite.passwordHint}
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
            id="invite-confirm-password"
            label={messages.invite.confirmPasswordLabel}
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
            ? messages.invite.continuingButton
            : messages.invite.continueButton}
        </Button>
      </form>
    </CardContent>
  );
}

interface AuthenticatorStepProps {
  token: string;
  secret: string;
  otpauthUri: string;
  onVerified: (codes: string[]) => void;
  onTokenInvalid: (message: string) => void;
}

function AuthenticatorStep({
  token,
  secret,
  otpauthUri,
  onVerified,
  onTokenInvalid,
}: AuthenticatorStepProps) {
  const {
    control,
    handleSubmit,
    setError,
    clearErrors,
    formState: { errors, isSubmitting },
  } = useForm<InviteVerifyFormValues>({
    resolver: createZodResolver<InviteVerifyFormValues>(inviteVerifySchema),
    mode: "onBlur",
    defaultValues: { code: "" },
  });
  const [failure, setFailure] = useState<FailurePresentation | null>(null);
  const summaryRef = useFocusOnError(failure);

  const onValid = async (values: InviteVerifyFormValues) => {
    if (token === "") {
      onTokenInvalid(messages.invite.missingTokenMessage);
      return;
    }
    setFailure(null);
    clearErrors();
    try {
      const result = await verifyInvite({ token, code: values.code });
      onVerified(result.recovery_codes);
    } catch (error) {
      const presentation = presentFailure(error, ["code"]);
      if (presentation.tokenInvalidMessage !== null) {
        onTokenInvalid(presentation.tokenInvalidMessage);
        return;
      }
      if (presentation.fieldMessages.code !== undefined) {
        setError("code", {
          type: "server",
          message: presentation.fieldMessages.code,
        });
      }
      setFailure(presentation);
    }
  };

  return (
    <CardContent>
      <StepIndicator current={2} />
      <CardTitle className="mt-4">{messages.invite.totpTitle}</CardTitle>
      <CardDescription className="mt-2">
        {messages.invite.totpDescription}
      </CardDescription>

      <div className="mt-6 flex justify-center rounded-control border border-border bg-white p-4">
        <QRCodeSVG
          value={otpauthUri}
          size={192}
          level="M"
          marginSize={2}
          bgColor="#FFFFFF"
          fgColor="#0F172A"
          title={messages.invite.qrLabel}
          className="h-48 w-48 max-w-full"
        />
      </div>

      <div className="mt-4">
        <p className="text-sm leading-5 font-semibold text-foreground">
          {messages.invite.manualSecretLabel}
        </p>
        <p className="mt-1 text-xs leading-4 font-medium text-muted-foreground">
          {messages.invite.manualSecretHint}
        </p>
        <code className="mt-2 block rounded-control border border-border bg-slate-50 p-3 font-mono text-sm leading-5 break-all text-foreground select-all">
          {secret}
        </code>
      </div>

      <form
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
          fieldErrors={
            failure !== null
              ? fieldLinks(errors, [{ name: "code", id: "invite-code" }])
              : []
          }
          requestId={failure?.requestId}
        />

        <FormField
          id="invite-code"
          label={messages.invite.codeLabel}
          hint={messages.invite.codeHint}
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
          type="submit"
          size="full"
          disabled={isSubmitting}
          className="mt-6"
        >
          {isSubmitting
            ? messages.invite.verifyingButton
            : messages.invite.verifyButton}
        </Button>
      </form>
    </CardContent>
  );
}

function RecoveryStep({
  codes,
  onContinue,
}: {
  codes: string[];
  onContinue: () => void;
}) {
  const [saved, setSaved] = useState(false);
  const [copyStatus, setCopyStatus] = useState<"idle" | "copied" | "failed">(
    "idle",
  );

  async function handleCopy() {
    try {
      if (typeof navigator.clipboard?.writeText !== "function") {
        throw new Error("Clipboard API unavailable");
      }
      await navigator.clipboard.writeText(codes.join("\n"));
      setCopyStatus("copied");
    } catch {
      setCopyStatus("failed");
    }
  }

  return (
    <CardContent>
      <StepIndicator current={3} />
      <p className="hidden text-section font-semibold text-foreground print:block">
        {messages.invite.printTitle}
      </p>
      <CardTitle className="mt-4 print:hidden">
        {messages.invite.recoveryTitle}
      </CardTitle>
      <p className="mt-2 text-sm leading-5 text-muted-foreground print:hidden">
        {messages.invite.recoveryDescription}
      </p>
      <p className="hidden text-xs leading-4 font-medium text-foreground print:block">
        {messages.invite.printWarning}
      </p>

      <ul
        aria-label={messages.invite.recoveryListLabel}
        className="mt-6 grid grid-cols-1 gap-2 rounded-control border border-border bg-slate-50 p-4 sm:grid-cols-2 print:grid-cols-2 print:bg-white"
      >
        {codes.map((code) => (
          <li
            key={code}
            className="font-mono text-sm leading-5 break-all text-foreground"
          >
            {code}
          </li>
        ))}
      </ul>

      <div className="mt-6 print:hidden">
        <div className="flex flex-col gap-2 sm:flex-row">
          <Button
            variant="outline"
            size="default"
            onClick={() => void handleCopy()}
          >
            {messages.invite.copyButton}
          </Button>
          <Button
            variant="outline"
            size="default"
            onClick={() => window.print()}
          >
            {messages.invite.printButton}
          </Button>
        </div>
        {copyStatus !== "idle" ? (
          <p
            role="status"
            className={
              copyStatus === "copied"
                ? "mt-2 text-sm leading-5 font-medium text-success"
                : "mt-2 text-sm leading-5 font-medium text-danger"
            }
          >
            {copyStatus === "copied"
              ? messages.invite.copySuccess
              : messages.invite.copyFailed}
          </p>
        ) : null}

        <div className="mt-6 flex min-h-11 items-center gap-3">
          <Checkbox
            id="invite-saved-codes"
            checked={saved}
            onCheckedChange={(checked) => setSaved(checked === true)}
          />
          <Label
            htmlFor="invite-saved-codes"
            className="cursor-pointer text-sm leading-5 font-normal"
          >
            {messages.invite.savedLabel}
          </Label>
        </div>

        <Button
          type="button"
          size="full"
          disabled={!saved}
          onClick={onContinue}
          className="mt-6"
        >
          {messages.invite.goToSignInButton}
        </Button>
      </div>
    </CardContent>
  );
}

function InvalidLinkCard({ message }: { message: string }) {
  return (
    <CardContent>
      <CardTitle>{messages.invite.invalidLinkTitle}</CardTitle>
      <p role="alert" className="mt-4 text-base leading-6 text-danger">
        {message}
      </p>
      <p className="mt-3 text-sm leading-5 text-muted-foreground">
        {messages.invite.invalidLinkHelp}
      </p>
    </CardContent>
  );
}

export function AcceptInviteFlow() {
  const router = useRouter();
  const tokenSnapshotRef = useRef<TokenSnapshot | null>(null);
  const getClientTokenSnapshot = useCallback((): TokenSnapshot => {
    if (tokenSnapshotRef.current === null) {
      const raw = new URLSearchParams(window.location.search).get("token");
      tokenSnapshotRef.current = {
        kind: "client",
        token: raw !== null && raw !== "" ? raw : null,
      };
    }
    return tokenSnapshotRef.current;
  }, []);

  const tokenSnapshot = useSyncExternalStore(
    subscribeToLocationChanges,
    getClientTokenSnapshot,
    getServerTokenSnapshot,
  );
  const [step, setStep] = useState<InviteStepState>({ kind: "password" });

  useEffect(() => {
    if (tokenSnapshot.kind !== "client") {
      return;
    }
    // Strip token from address bar synchronously before further requests can
    // send it in Referer, then reconcile Next's router state via router.replace
    // so history.state, useSearchParams and Back/Forward also exclude the token.
    // (Next's patched replaceState alone re-attaches its cached router tree.)
    if (window.location.search !== "" || window.location.hash !== "") {
      History.prototype.replaceState.call(
        window.history,
        null,
        "",
        window.location.pathname,
      );
      router.replace(window.location.pathname, { scroll: false });
    }
  }, [tokenSnapshot, router]);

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
          <span className="sr-only">{messages.staffHome.checking}</span>
        </CardContent>
      ) : null}

      {tokenSnapshot.kind === "client" && token === null ? (
        <InvalidLinkCard message={messages.invite.missingTokenMessage} />
      ) : null}

      {token !== null && step.kind === "invalid" ? (
        <InvalidLinkCard message={step.message} />
      ) : null}

      {token !== null && step.kind === "password" ? (
        <PasswordStep
          token={token}
          onAccepted={({ secret, otpauthUri }) =>
            setStep({ kind: "totp", secret, otpauthUri })
          }
          onTokenInvalid={(message) => setStep({ kind: "invalid", message })}
        />
      ) : null}

      {token !== null && step.kind === "totp" ? (
        <AuthenticatorStep
          token={token}
          secret={step.secret}
          otpauthUri={step.otpauthUri}
          onVerified={(codes) => setStep({ kind: "recovery", codes })}
          onTokenInvalid={(message) => setStep({ kind: "invalid", message })}
        />
      ) : null}

      {token !== null && step.kind === "recovery" ? (
        <RecoveryStep
          codes={step.codes}
          onContinue={() => {
            setStep({ kind: "done" });
            router.push("/staff/sign-in");
          }}
        />
      ) : null}

      {token !== null && step.kind === "done" ? (
        <CardContent>
          <p role="status" className="text-sm leading-5 text-muted-foreground">
            {messages.common.redirecting}
          </p>
        </CardContent>
      ) : null}
    </AuthShell>
  );
}
