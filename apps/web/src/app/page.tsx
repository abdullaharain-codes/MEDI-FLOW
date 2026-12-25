"use client";

import { useEffect, useState } from "react";

type HealthResponse = {
  status: "ok" | "degraded";
  mysql: "ok" | "unavailable";
  redis: "ok" | "unavailable";
};

type LoadState =
  | { kind: "loading" }
  | { kind: "ready"; health: HealthResponse }
  | { kind: "error"; message: string };

const HEALTH_URL = "/api/v1/health";

function statusLabel(value: "ok" | "unavailable"): string {
  return value === "ok" ? "OK" : "Unavailable";
}

export default function HomePage() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();

    async function loadHealth() {
      try {
        const response = await fetch(HEALTH_URL, {
          signal: controller.signal,
          cache: "no-store",
        });
        const data = (await response.json()) as HealthResponse;
        if (!response.ok && data.status !== "degraded") {
          throw new Error(`Health request failed (${response.status})`);
        }
        setState({ kind: "ready", health: data });
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        const message = error instanceof Error ? error.message : "Unable to reach the API.";
        setState({ kind: "error", message });
      }
    }

    void loadHealth();
    return () => {
      controller.abort();
    };
  }, []);

  return (
    <main className="min-h-screen px-6 py-10">
      <div className="mx-auto max-w-2xl rounded-lg border border-[var(--border)] bg-[var(--surface)] p-6 shadow-sm">
        <p className="text-sm font-semibold uppercase tracking-wide text-slate-600">MediFlow</p>
        <h1 className="mt-2 text-2xl font-semibold">Local setup health</h1>
        <p className="mt-2 text-sm text-slate-700">
          This page checks the API health endpoint and reports MySQL and Redis status.
        </p>

        {state.kind === "loading" ? (
          <p className="mt-6 rounded border border-[var(--border)] p-4" role="status">
            Checking API health...
          </p>
        ) : null}

        {state.kind === "error" ? (
          <div className="mt-6 rounded border border-red-200 bg-red-50 p-4" role="alert">
            <p className="font-medium text-[var(--bad)]">Health check failed</p>
            <p className="mt-1 text-sm text-slate-700">{state.message}</p>
            <p className="mt-2 text-sm text-slate-700">
              Confirm the API is running and reachable through the Next.js /api rewrite.
            </p>
          </div>
        ) : null}

        {state.kind === "ready" ? (
          <div className="mt-6 space-y-3" aria-label="health result">
            <div className="rounded border border-[var(--border)] p-4">
              <p className="text-sm text-slate-600">Overall status</p>
              <p
                className={`mt-1 text-lg font-semibold ${
                  state.health.status === "ok" ? "text-[var(--ok)]" : "text-[var(--bad)]"
                }`}
              >
                {state.health.status === "ok" ? "OK" : "Degraded"}
              </p>
            </div>
            <dl className="grid gap-3 sm:grid-cols-2">
              <div className="rounded border border-[var(--border)] p-4">
                <dt className="text-sm text-slate-600">MySQL</dt>
                <dd className="mt-1 font-medium">{statusLabel(state.health.mysql)}</dd>
              </div>
              <div className="rounded border border-[var(--border)] p-4">
                <dt className="text-sm text-slate-600">Redis</dt>
                <dd className="mt-1 font-medium">{statusLabel(state.health.redis)}</dd>
              </div>
            </dl>
          </div>
        ) : null}
      </div>
    </main>
  );
}
