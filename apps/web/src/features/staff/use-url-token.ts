"use client";

import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";
import { useRouter } from "next/navigation";

export type UrlTokenSnapshot =
  | { kind: "server" }
  | { kind: "client"; token: string | null };

const SERVER_TOKEN_SNAPSHOT: UrlTokenSnapshot = { kind: "server" };

function subscribeToLocationChanges(): () => void {
  // Token is read once per mount; history.replaceState does not change route content.
  return () => {};
}

function getServerTokenSnapshot(): UrlTokenSnapshot {
  return SERVER_TOKEN_SNAPSHOT;
}

/**
 * Shared single-use link token reader for invite and password-reset screens.
 * - Reads `?token=` once per mount into a stable snapshot, so stripping the query
 *   never flips the screen to its no-token state mid-flow.
 * - Strips token from the address bar before further requests can send it in
 *   Referer, then reconciles Next's router state via `router.replace` so
 *   `history.state`, `useSearchParams` and Back/Forward also exclude the token.
 *   (Next's patched replaceState alone re-attaches its cached router tree.)
 */
export function useUrlToken(): UrlTokenSnapshot {
  const router = useRouter();
  const tokenSnapshotRef = useRef<UrlTokenSnapshot | null>(null);
  const getClientTokenSnapshot = useCallback((): UrlTokenSnapshot => {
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

  useEffect(() => {
    if (tokenSnapshot.kind !== "client") {
      return;
    }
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

  return tokenSnapshot;
}
