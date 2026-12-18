import { useEffect, useRef } from "react";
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
  readonly currentRevision?: number;
  readonly traceId?: string;

  constructor(shape: PeopleErrorShape) {
    super(shape.message);
    this.name = "PeopleApiError";
    this.statusCode = shape.statusCode;
    this.code = shape.code;
    this.retryable = shape.retryable;
    this.currentRevision = shape.currentRevision;
    this.traceId = shape.traceId;
  }
}

export interface PeopleTransport {
  exchangeSession(invitationToken: string): Promise<ScopedSession>;
  getPickup(session: ScopedSession): Promise<DriverView | GuestView>;
  postRunAction(
    session: ScopedSession,
    runId: string,
    body: RunActionRequest
  ): Promise<DriverView>;
  postReadiness(session: ScopedSession, body: ReadinessRequest): Promise<GuestView>;
  getInbox(session: ScopedSession, cursor?: string | null): Promise<InboxResponse>;
  getArrivalHealth?(session?: ScopedSession): Promise<ArrivalHealthItem[]>;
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

async function parseErrorResponse(res: Response): Promise<PeopleApiError> {
  try {
    const data = (await res.json()) as Partial<PeopleErrorShape>;
    return new PeopleApiError({
      statusCode: res.status,
      code: data.code ?? `HTTP_${res.status}`,
      message: data.message ?? res.statusText ?? "Request failed",
      retryable: Boolean(data.retryable ?? (res.status >= 500 || res.status === 429)),
      currentRevision: data.currentRevision,
      traceId: data.traceId,
    });
  } catch {
    return new PeopleApiError({
      statusCode: res.status,
      code: `HTTP_${res.status}`,
      message: res.statusText || "Request failed",
      retryable: res.status >= 500 || res.status === 429,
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
    exchangeSession(invitationToken: string) {
      return request<ScopedSession>("/v1/sessions/exchange", {
        method: "POST",
        body: JSON.stringify({ invitationToken }),
      });
    },
    getPickup(session: ScopedSession) {
      return request<DriverView | GuestView>("/v1/me/pickup", { method: "GET" }, session);
    },
    postRunAction(session: ScopedSession, runId: string, body: RunActionRequest) {
      return request<DriverView>(
        `/v1/me/runs/${encodeURIComponent(runId)}/actions`,
        {
          method: "POST",
          headers: { "Idempotency-Key": body.idempotencyKey },
          body: JSON.stringify(body),
        },
        session
      );
    },
    postReadiness(session: ScopedSession, body: ReadinessRequest) {
      return request<GuestView>(
        "/v1/me/readiness",
        {
          method: "POST",
          headers: { "Idempotency-Key": body.idempotencyKey },
          body: JSON.stringify(body),
        },
        session
      );
    },
    getInbox(session: ScopedSession, cursor?: string | null) {
      const qs = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
      return request<InboxResponse>(`/v1/me/inbox${qs}`, { method: "GET" }, session);
    },
  };
}

/**
 * Poll active people screens every 2-5s while visible, backing off when hidden.
 */
export function useVisibilityAwarePolling(
  callback: () => void | Promise<void>,
  enabled = true,
  activeMs = 3000,
  hiddenBackoffMs = 15000
): void {
  const savedCallback = useRef(callback);
  savedCallback.current = callback;

  useEffect(() => {
    if (!enabled || typeof document === "undefined") return;

    let timer: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    const scheduleNext = () => {
      if (cancelled) return;
      const delay = document.hidden ? hiddenBackoffMs : activeMs;
      timer = setTimeout(async () => {
        if (cancelled) return;
        try {
          await savedCallback.current();
        } finally {
          scheduleNext();
        }
      }, delay);
    };

    const onVisibilityChange = () => {
      if (timer !== null) {
        clearTimeout(timer);
        timer = null;
      }
      if (!document.hidden && !cancelled) {
        void savedCallback.current();
      }
      scheduleNext();
    };

    document.addEventListener("visibilitychange", onVisibilityChange);
    scheduleNext();

    return () => {
      cancelled = true;
      if (timer !== null) clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [enabled, activeMs, hiddenBackoffMs]);
}
