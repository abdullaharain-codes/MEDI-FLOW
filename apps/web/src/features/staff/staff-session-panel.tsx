"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, getMe, signOut, type MeResponse } from "@/lib/api";
import { messages } from "@/lib/messages";
import { AuthShell } from "@/components/shared/auth-shell";
import { ErrorSummary } from "@/components/shared/error-summary";
import { Button } from "@/components/ui/button";
import { CardContent, CardTitle } from "@/components/ui/card";
import { presentFailure } from "@/features/staff/errors";

type SessionView =
  | { kind: "loading" }
  | { kind: "redirecting" }
  | { kind: "ready"; email: string }
  | { kind: "error"; message: string; requestId: string | null };

export function StaffSessionPanel() {
  const router = useRouter();
  const [view, setView] = useState<SessionView>({ kind: "loading" });
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<{
    message: string;
    requestId: string | null;
  } | null>(null);
  const mePromiseRef = useRef<Promise<MeResponse> | null>(null);

  useEffect(() => {
    // Fetch /auth/me once on mount (never poll; StrictMode shares this promise).
    if (mePromiseRef.current === null) {
      mePromiseRef.current = getMe();
    }
    let active = true;
    mePromiseRef.current
      .then((result) => {
        if (active) {
          setView({ kind: "ready", email: result.email });
        }
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }
        if (error instanceof ApiError && error.status === 401) {
          setView({ kind: "redirecting" });
          router.replace("/staff/sign-in");
          return;
        }
        const failure = presentFailure(error, []);
        const detail =
          failure.summaryLines[0] ?? messages.errors.sessionLoadFailed;
        setView({
          kind: "error",
          message: detail,
          requestId: failure.requestId,
        });
      });

    return () => {
      active = false;
    };
  }, [router]);

  const handleRetry = useCallback(() => {
    setView({ kind: "loading" });
    getMe()
      .then((result) => {
        setView({ kind: "ready", email: result.email });
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) {
          setView({ kind: "redirecting" });
          router.replace("/staff/sign-in");
          return;
        }
        const failure = presentFailure(error, []);
        const detail =
          failure.summaryLines[0] ?? messages.errors.sessionLoadFailed;
        setView({
          kind: "error",
          message: detail,
          requestId: failure.requestId,
        });
      });
  }, [router]);

  const handleSignOut = useCallback(async () => {
    setSigningOut(true);
    setSignOutError(null);
    try {
      await signOut();
      router.replace("/staff/sign-in");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        router.replace("/staff/sign-in");
        return;
      }
      const failure = presentFailure(error, []);
      setSignOutError({
        message:
          failure.summaryLines.join(" ") || messages.errors.sessionLoadFailed,
        requestId: failure.requestId,
      });
      setSigningOut(false);
    }
  }, [router]);

  return (
    <AuthShell>
      <CardContent>
        <CardTitle>{messages.staffHome.title}</CardTitle>

        {view.kind === "loading" || view.kind === "redirecting" ? (
          <div className="mt-6" role="status">
            <div
              className="h-6 w-2/3 animate-pulse rounded bg-slate-200"
              aria-hidden="true"
            />
            <p className="mt-3 text-sm leading-5 text-muted-foreground">
              {messages.staffHome.checking}
            </p>
          </div>
        ) : null}

        {view.kind === "error" ? (
          <div className="mt-6">
            <ErrorSummary
              title={messages.staffHome.errorTitle}
              summaryMessages={[view.message]}
              requestId={view.requestId}
            />
            <Button
              type="button"
              variant="outline"
              size="full"
              onClick={handleRetry}
            >
              {messages.staffHome.retryButton}
            </Button>
          </div>
        ) : null}

        {view.kind === "ready" ? (
          <div className="mt-6">
            <p className="text-sm leading-5 text-muted-foreground">
              {messages.staffHome.signedInAsLabel}
            </p>
            <p className="mt-1 text-base leading-6 font-semibold break-all text-foreground">
              {view.email}
            </p>

            {signOutError ? (
              <div className="mt-4">
                <ErrorSummary
                  summaryMessages={[signOutError.message]}
                  requestId={signOutError.requestId}
                />
              </div>
            ) : null}

            <Button
              type="button"
              size="full"
              disabled={signingOut}
              onClick={() => void handleSignOut()}
              className="mt-6"
            >
              {signingOut
                ? messages.staffHome.signingOutButton
                : messages.staffHome.signOutButton}
            </Button>
          </div>
        ) : null}
      </CardContent>
    </AuthShell>
  );
}
