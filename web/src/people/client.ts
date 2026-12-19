import { useEffect, useRef, useState } from "react";
import type {
  ArrivalHealthItem,
  DriverView,
  GuestView,
  InboxResponse,
  PeopleErrorShape,
  ReadinessRequest,
  RunActionRequest,
  ScopedSession,
} from "./types";

export class PeopleApiError extends Error {
  readonly statusCode: number;
  readonly code: string;
  readonly retryable: boolean;
  readonly retryAfterSec?: number;
  readonly currentRevision?: number;
  readonly traceId?: string;

  constructor(shape: PeopleErrorShape) {
    super(shape.message);
    this.name = "PeopleApiError";
    this.statusCode = shape.statusCode;
    this.code = shape.code;
    this.retryable = shape.retryable;
    this.retryAfterSec = shape.retryAfterSec;
    this.currentRevision = shape.currentRevision;
    this.traceId = shape.traceId;
  }
}

export interface RequestOptions {
  signal?: AbortSignal;
}

export interface PeopleTransport {
  exchangeSession(invitationToken: string, options?: RequestOptions): Promise<ScopedSession>;
  getPickup(session: ScopedSession, options?: RequestOptions): Promise<DriverView | GuestView>;
  postRunAction(
    session: ScopedSession,
    runId: string,
    body: RunActionRequest,
    options?: RequestOptions
  ): Promise<DriverView>;
  postReadiness(
    session: ScopedSession,
    body: ReadinessRequest,
    options?: RequestOptions
  ): Promise<GuestView>;
  getInbox(
    session: ScopedSession,
    cursor?: string | null,
    options?: RequestOptions
  ): Promise<InboxResponse>;
  getArrivalHealth?(
    session?: ScopedSession,
    options?: RequestOptions
  ): Promise<ArrivalHealthItem[]>;
}

/**
 * Extract an invitation token from URL query/hash and immediately scrub it from
 * browser URL/history so short-lived tokens never leak in logs or referrers.
 */
export function extractAndStripInvitationToken(): string | null {
  if (typeof window === "undefined") return null;
  const url = new URL(window.location.href);
  let token = url.searchParams.get("token");
  let changed = false;

  if (token) {
    url.searchParams.delete("token");
    changed = true;
  }

  if (!token && url.hash) {
    const hashParams = new URLSearchParams(url.hash.replace(/^#/, ""));
    const hashToken = hashParams.get("token");
    if (hashToken) {
      token = hashToken;
      hashParams.delete("token");
      const remaining = hashParams.toString();
      url.hash = remaining ? `#${remaining}` : "";
      changed = true;
    }
  }

  if (changed && typeof window.history?.replaceState === "function") {
    window.history.replaceState({}, document.title, url.pathname + url.search + url.hash);
  }
  return token;
}

export function createIdempotencyKey(prefix = "ppl"): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function isAbortError(err: unknown): boolean {
  return err instanceof DOMException
    ? err.name === "AbortError"
    : typeof err === "object" &&
        err !== null &&
        "name" in err &&
        (err as { name: unknown }).name === "AbortError";
}

function parseRetryAfterHeader(headerValue: string | null): number | undefined {
  if (!headerValue) return undefined;
  const trimmed = headerValue.trim();
  if (/^\d+$/.test(trimmed)) {
    return Math.max(0, Number.parseInt(trimmed, 10));
  }
  const parsedMs = Date.parse(trimmed);
  if (!Number.isNaN(parsedMs)) {
    return Math.max(0, Math.ceil((parsedMs - Date.now()) / 1000));
  }
  return undefined;
}

async function parseErrorResponse(res: Response): Promise<PeopleApiError> {
  const headerRetryAfter = parseRetryAfterHeader(res.headers.get("Retry-After"));
  try {
    const data = (await res.json()) as Partial<PeopleErrorShape>;
    return new PeopleApiError({
      statusCode: res.status,
      code: data.code ?? `HTTP_${res.status}`,
      message: data.message ?? res.statusText ?? "Request failed",
      retryable: Boolean(data.retryable ?? (res.status >= 500 || res.status === 429)),
      retryAfterSec: data.retryAfterSec ?? headerRetryAfter,
      currentRevision: data.currentRevision,
      traceId: data.traceId,
    });
  } catch {
    return new PeopleApiError({
      statusCode: res.status,
      code: `HTTP_${res.status}`,
      message: res.statusText || "Request failed",
      retryable: res.status >= 500 || res.status === 429,
      retryAfterSec: headerRetryAfter,
    });
  }
}

export function createHttpPeopleClient(baseUrl: string): PeopleTransport {
  const root = baseUrl.replace(/\/+$/, "");

  async function request<T>(
    path: string,
    init: RequestInit,
    session?: ScopedSession
  ): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(init.headers as Record<string, string> | undefined),
    };
    if (session?.token) {
      headers.Authorization = `Bearer ${session.token}`;
    }

    const res = await fetch(`${root}${path}`, {
      ...init,
      headers,
      cache: "no-store",
      credentials: "omit",
      referrerPolicy: "no-referrer",
    });
    if (!res.ok) {
      throw await parseErrorResponse(res);
    }
    return (await res.json()) as T;
  }

  return {
    exchangeSession(invitationToken: string, options?: RequestOptions) {
      return request<ScopedSession>("/v1/sessions/exchange", {
        method: "POST",
        body: JSON.stringify({ invitationToken }),
        signal: options?.signal,
      });
    },
    getPickup(session: ScopedSession, options?: RequestOptions) {
      return request<DriverView | GuestView>(
        "/v1/me/pickup",
        { method: "GET", signal: options?.signal },
        session
      );
    },
    postRunAction(
      session: ScopedSession,
      runId: string,
      body: RunActionRequest,
      options?: RequestOptions
    ) {
      return request<DriverView>(
        `/v1/me/runs/${encodeURIComponent(runId)}/actions`,
        {
          method: "POST",
          headers: { "Idempotency-Key": body.idempotencyKey },
          body: JSON.stringify(body),
          signal: options?.signal,
        },
        session
      );
    },
    postReadiness(
      session: ScopedSession,
      body: ReadinessRequest,
      options?: RequestOptions
    ) {
      return request<GuestView>(
        "/v1/me/readiness",
        {
          method: "POST",
          headers: { "Idempotency-Key": body.idempotencyKey },
          body: JSON.stringify(body),
          signal: options?.signal,
        },
        session
      );
    },
    getInbox(session: ScopedSession, cursor?: string | null, options?: RequestOptions) {
      const qs = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
      return request<InboxResponse>(
        `/v1/me/inbox${qs}`,
        { method: "GET", signal: options?.signal },
        session
      );
    },
  };
}

export type PollOutcome = boolean | { ok: boolean; retryAfterMs?: number } | void;

/**
 * Poll active people screens every 2-5s while visible:
 * - Backs off when document.hidden is true
 * - Exponentially backs off on repeated failures (callback throws or returns false)
 * - Honors server Retry-After cooldowns when returned on 429/503 responses
 * - Cancels in-flight AbortController, timers, and listeners cleanly on unmount
 */
export function useVisibilityAwarePolling(
  callback: (signal: AbortSignal) => Promise<PollOutcome> | PollOutcome,
  enabled = true,
  activeMs = 3000,
  hiddenBackoffMs = 15000,
  maxErrorBackoffMs = 30000
): void {
  const savedCallback = useRef(callback);
  savedCallback.current = callback;

  useEffect(() => {
    if (!enabled || typeof document === "undefined") return;

    let timer: ReturnType<typeof setTimeout> | null = null;
    let activeController: AbortController | null = null;
    let cancelled = false;
    let consecutiveErrors = 0;
    let forcedDelayMs = 0;

    const clearTimer = () => {
      if (timer !== null) {
        clearTimeout(timer);
        timer = null;
      }
    };

    const nextDelay = () => {
      const base = document.hidden ? hiddenBackoffMs : activeMs;
      const exp =
        consecutiveErrors === 0
          ? base
          : Math.min(base * 2 ** consecutiveErrors, maxErrorBackoffMs);
      return Math.max(exp, forcedDelayMs);
    };

    const runOnce = async () => {
      if (cancelled) return;
      activeController?.abort();
      const controller = new AbortController();
      activeController = controller;
      forcedDelayMs = 0;
      try {
        const result = await savedCallback.current(controller.signal);
        if (result === false) {
          consecutiveErrors += 1;
        } else if (typeof result === "object" && result !== null && !result.ok) {
          consecutiveErrors += 1;
          if (typeof result.retryAfterMs === "number" && result.retryAfterMs > 0) {
            forcedDelayMs = Math.min(result.retryAfterMs, 120000);
          }
        } else {
          consecutiveErrors = 0;
        }
      } catch (err) {
        if (!isAbortError(err)) {
          consecutiveErrors += 1;
          if (err instanceof PeopleApiError && err.retryAfterSec && err.retryAfterSec > 0) {
            forcedDelayMs = Math.min(err.retryAfterSec * 1000, 120000);
          }
        }
      } finally {
        if (activeController === controller) {
          activeController = null;
        }
      }
    };

    const scheduleNext = () => {
      if (cancelled) return;
      clearTimer();
      timer = setTimeout(async () => {
        if (cancelled) return;
        await runOnce();
        scheduleNext();
      }, nextDelay());
    };

    const onVisibilityChange = () => {
      clearTimer();
      if (!document.hidden && !cancelled) {
        consecutiveErrors = 0;
        void runOnce().finally(scheduleNext);
      } else {
        scheduleNext();
      }
    };

    document.addEventListener("visibilitychange", onVisibilityChange);
    scheduleNext();

    return () => {
      cancelled = true;
      clearTimer();
      activeController?.abort();
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [enabled, activeMs, hiddenBackoffMs, maxErrorBackoffMs]);
}

/**
 * Lightweight tick hook for updating relative "last synced X sec ago" displays
 * and flagging stale sync state even when server responses remain unchanged.
 */
export function useNowTick(enabled = true, intervalMs = 5000): number {
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    if (!enabled) return;
    const id = setInterval(() => {
      setNowMs(Date.now());
    }, intervalMs);
    return () => clearInterval(id);
  }, [enabled, intervalMs]);

  return nowMs;
}

/**
 * Subscribe to browser online/offline events with clean listener teardown.
 */
export function useOnlineStatus(): boolean {
  const [online, setOnline] = useState<boolean>(() =>
    typeof navigator !== "undefined" ? navigator.onLine : true
  );

  useEffect(() => {
    if (typeof window === "undefined") return;
    const handleOnline = () => setOnline(true);
    const handleOffline = () => setOnline(false);

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, []);

  return online;
}
