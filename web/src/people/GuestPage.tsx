import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import {
  PeopleApiError,
  type PollOutcome,
  createIdempotencyKey,
  extractAndStripInvitationToken,
  isAbortError,
  useNowTick,
  useOnlineStatus,
  useVisibilityAwarePolling,
  type PeopleTransport,
} from "./client";
import { t } from "./i18n";
import { MockPeopleApi, defaultMockPeopleClient } from "./mockApi";
import type {
  GuestView,
  InboxEntry,
  Locale,
  MockScenario,
  ReadinessState,
  ScopedSession,
} from "./types";

export interface GuestPageProps {
  transport?: PeopleTransport;
  initialLocale?: Locale;
  initialToken?: string;
  coordinatorContact?: string;
}

const PALETTE = {
  ivory: "#F8F6F1",
  navy: "#14283F",
  saffron: "#D89532",
  emerald: "#17866B",
  amber: "#E4A11B",
  red: "#C94444",
};

const STALE_CLIENT_SYNC_MS = 30000;

const WARM_WAIT_STEPS: ReadinessState[] = [
  "EXPECTED_ARRIVAL",
  "ARRIVED_AT_STATION",
  "WAITING_INDOORS",
  "READY_FOR_PICKUP",
  "VEHICLE_AT_MEETING_POINT",
  "PICKED_UP",
];

const cardStyle: CSSProperties = {
  background: "#FFFFFF",
  color: PALETTE.navy,
  border: "1px solid #D8D4CA",
  borderRadius: "14px",
  padding: "1.1rem",
  width: "100%",
  maxWidth: "30rem",
  boxSizing: "border-box",
  overflowWrap: "anywhere",
  margin: "0 auto",
  boxShadow: "0 4px 16px rgba(20, 40, 63, 0.06)",
};

function formatIst(iso: string | null): string {
  if (!iso) return "--:--";
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) return "--:--";
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

function mergeInboxUnique(existing: InboxEntry[], incoming: InboxEntry[]): InboxEntry[] {
  const byId = new Map<string, InboxEntry>();
  for (const item of existing) {
    byId.set(item.logicalMessageId, item);
  }
  for (const item of incoming) {
    byId.set(item.logicalMessageId, item);
  }
  return Array.from(byId.values()).sort((a, b) => b.revision - a.revision);
}

export function GuestPage({
  transport = defaultMockPeopleClient,
  initialLocale = "en",
  initialToken,
  coordinatorContact,
}: GuestPageProps = {}) {
  const [locale, setLocale] = useState<Locale>(initialLocale);
  const [session, setSession] = useState<ScopedSession | null>(null);
  const [view, setView] = useState<GuestView | null>(null);
  const [inboxItems, setInboxItems] = useState<InboxEntry[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [inFlight, setInFlight] = useState(false);
  const [networkOffline, setNetworkOffline] = useState(false);
  const [reconciledAlert, setReconciledAlert] = useState(false);
  const [readinessConflict, setReadinessConflict] = useState(false);
  const [authError, setAuthError] = useState<{ code: number; message: string } | null>(null);
  const [scenario, setScenario] = useState<MockScenario>("normal");
  const [lastClientSyncMs, setLastClientSyncMs] = useState<number | null>(null);

  const browserOnline = useOnlineStatus();
  const wasOfflineRef = useRef(false);
  const reconcileInFlightRef = useRef(false);
  const actionInFlightRef = useRef(false);
  const tokenRef = useRef<string | null>(initialToken ?? null);
  const preOfflineSnapshotRef = useRef<{
    revision: number;
    readinessState: ReadinessState;
    meetingPoint: string | null;
    driverName: string | null;
  } | null>(null);

  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const isMockTransport = transport instanceof MockPeopleApi;
  const isPickedUp = view?.readinessState === "PICKED_UP";
  const isOffline = !browserOnline || networkOffline || Boolean(view?.staleFeed);
  const nowMs = useNowTick(!isPickedUp && !authError, 5000);

  useEffect(() => {
    if (isOffline && !wasOfflineRef.current && view) {
      wasOfflineRef.current = true;
      preOfflineSnapshotRef.current = {
        revision: view.revision,
        readinessState: view.readinessState,
        meetingPoint: view.meetingPoint,
        driverName: view.driverName,
      };
    }
  }, [isOffline, view]);

  const bootstrap = useCallback(
    async (signal?: AbortSignal) => {
      try {
        if (isMockTransport && typeof window !== "undefined") {
          const url = new URL(window.location.href);
          const requestedScenario = url.searchParams.get("scenario") as MockScenario | null;
          if (requestedScenario) {
            transport.setScenario(requestedScenario);
            setScenario(requestedScenario);
          } else {
            setScenario(transport.getScenario());
          }
        }

        if (!tokenRef.current) {
          tokenRef.current = initialToken ?? extractAndStripInvitationToken();
        }
        const token = tokenRef.current ?? (isMockTransport ? "gst-g1" : "");
        if (!token) {
          if (mountedRef.current) {
            setAuthError({ code: 401, message: "Session expired" });
          }
          return;
        }
        const nextSession = await transport.exchangeSession(token, { signal });
        if (!mountedRef.current) return;
        setSession(nextSession);
        const [pickup, inboxResp] = await Promise.all([
          transport.getPickup(nextSession, { signal }) as Promise<GuestView>,
          transport.getInbox(nextSession, null, { signal }).catch(() => null),
        ]);
        if (!mountedRef.current) return;
        setView(pickup);
        setInboxItems(inboxResp ? inboxResp.items : pickup.inbox);
        setNextCursor(inboxResp?.nextCursor ?? null);
        setLastClientSyncMs(Date.now());
        setNetworkOffline(Boolean(pickup.staleFeed));
        setAuthError(null);
      } catch (err) {
        if (isAbortError(err) || !mountedRef.current) return;
        if (
          err instanceof PeopleApiError &&
          (err.statusCode === 401 || err.statusCode === 403 || err.statusCode === 404)
        ) {
          setAuthError({ code: err.statusCode, message: err.message });
        } else {
          setNetworkOffline(true);
        }
      }
    },
    [initialToken, isMockTransport, transport]
  );

  useEffect(() => {
    const controller = new AbortController();
    void bootstrap(controller.signal);
    return () => {
      controller.abort();
    };
  }, [bootstrap]);

  const refreshAndReconcile = useCallback(
    async (signal?: AbortSignal, allowMockReconcile = false): Promise<PollOutcome> => {
      if (!session || reconcileInFlightRef.current) return true;
      reconcileInFlightRef.current = true;
      try {
        if (allowMockReconcile && isMockTransport) {
          transport.reconcileAfterOffline();
          setScenario(transport.getScenario());
        }
        const [latest, inboxResp] = await Promise.all([
          transport.getPickup(session, { signal }) as Promise<GuestView>,
          transport.getInbox(session, null, { signal }).catch(() => null),
        ]);
        if (!mountedRef.current) return true;

        const prev = preOfflineSnapshotRef.current;
        if (wasOfflineRef.current && !latest.staleFeed && prev) {
          const changed =
            latest.revision !== prev.revision ||
            latest.readinessState !== prev.readinessState ||
            latest.meetingPoint !== prev.meetingPoint ||
            latest.driverName !== prev.driverName;
          if (changed) {
            setReconciledAlert(true);
          }
          wasOfflineRef.current = false;
          preOfflineSnapshotRef.current = null;
        }

        setView(latest);
        if (inboxResp) {
          setInboxItems((curr) => mergeInboxUnique(curr, inboxResp.items));
          setNextCursor((currCursor) => currCursor ?? inboxResp.nextCursor);
        }
        if (!latest.staleFeed) {
          setLastClientSyncMs(Date.now());
        }
        setNetworkOffline(Boolean(latest.staleFeed));
        setAuthError(null);
        return !latest.staleFeed;
      } catch (err) {
        if (isAbortError(err) || !mountedRef.current) return true;
        if (
          err instanceof PeopleApiError &&
          (err.statusCode === 401 || err.statusCode === 403 || err.statusCode === 404)
        ) {
          setAuthError({ code: err.statusCode, message: err.message });
          return false;
        }
        setNetworkOffline(true);
        return err instanceof PeopleApiError && err.retryAfterSec
          ? { ok: false, retryAfterMs: err.retryAfterSec * 1000 }
          : false;
      } finally {
        reconcileInFlightRef.current = false;
      }
    },
    [isMockTransport, session, transport]
  );

  useEffect(() => {
    if (!browserOnline || !session || !wasOfflineRef.current) return;
    const controller = new AbortController();
    void refreshAndReconcile(controller.signal, true);
    return () => {
      controller.abort();
    };
  }, [browserOnline, refreshAndReconcile, session]);

  useVisibilityAwarePolling(
    (signal) => refreshAndReconcile(signal, false),
    Boolean(session) && !authError && !isPickedUp && browserOnline,
    3000,
    15000,
    30000
  );

  async function loadEarlierInbox() {
    if (!session || !nextCursor || inFlight) return;
    setInFlight(true);
    try {
      const older = await transport.getInbox(session, nextCursor);
      if (!mountedRef.current) return;
      setInboxItems((curr) => mergeInboxUnique(curr, older.items));
      setNextCursor(older.nextCursor);
    } catch {
      // Ignore transient pagination errors; polling preserves existing items
    } finally {
      actionInFlightRef.current = false;
      if (mountedRef.current) {
        setInFlight(false);
      }
    }
  }

  async function submitReadiness(status: "READY" | "NEEDS_ASSISTANCE") {
    if (!session || !view || inFlight || actionInFlightRef.current || isOffline) return;
    actionInFlightRef.current = true;
    setInFlight(true);
    setReconciledAlert(false);
    setReadinessConflict(false);
    try {
      const updated = await transport.postReadiness(session, {
        status,
        expectedRevision: view.revision,
        idempotencyKey: createIdempotencyKey(`gst-${status.toLowerCase()}`),
      });
      if (!mountedRef.current) return;
      setView(updated);
      setLastClientSyncMs(Date.now());
      setNetworkOffline(false);
    } catch (err) {
      if (isAbortError(err) || !mountedRef.current) return;
      if (err instanceof PeopleApiError && err.statusCode === 409) {
        setReadinessConflict(true);
        await refreshAndReconcile();
      } else if (
        err instanceof PeopleApiError &&
        (err.statusCode === 401 || err.statusCode === 403)
      ) {
        setAuthError({ code: err.statusCode, message: err.message });
      } else {
        setNetworkOffline(true);
      }
    } finally {
      actionInFlightRef.current = false;
      if (mountedRef.current) {
        setInFlight(false);
      }
    }
  }

  function handleScenarioChange(next: MockScenario) {
    if (!isMockTransport) return;
    setScenario(next);
    transport.setScenario(next);
    setAuthError(null);
    setReconciledAlert(false);
    setReadinessConflict(false);
    setInboxItems([]);
    setNextCursor(null);
    if (!session) {
      void bootstrap();
    } else {
      void refreshAndReconcile();
    }
  }

  const clientAgeSec =
    lastClientSyncMs !== null ? Math.max(0, Math.floor((nowMs - lastClientSyncMs) / 1000)) : null;
  const syncTimedOut =
    !isPickedUp && lastClientSyncMs !== null && nowMs - lastClientSyncMs >= STALE_CLIENT_SYNC_MS;

  if (authError) {
    const expired = authError.code === 401;
    const fallbackContact =
      coordinatorContact ?? view?.coordinatorContact ?? (isMockTransport ? "+91-98000-00101" : null);
    return (
      <main
        className="min-h-screen p-4"
        style={{ background: PALETTE.ivory, color: PALETTE.navy, padding: "1.25rem" }}
      >
        <section style={cardStyle} aria-live="polite">
          <h1 style={{ fontSize: "1.25rem", fontWeight: 700, marginBottom: "0.5rem" }}>
            {t(locale, expired ? "common.expiredTitle" : "common.forbiddenTitle")}
          </h1>
          <p style={{ marginBottom: "0.75rem", lineHeight: 1.5 }}>
            {t(locale, expired ? "common.expiredBody" : "common.forbiddenBody")}
          </p>
          <p style={{ marginBottom: "0.9rem", fontSize: "0.9rem", color: "#334E68" }}>
            {t(locale, "guest.contactHelp")}
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.6rem" }}>
            {fallbackContact && (
              <a
                href={`tel:${fallbackContact}`}
                className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  minHeight: "44px",
                  textDecoration: "none",
                  background: "#FFFFFF",
                  color: PALETTE.navy,
                  border: `1px solid ${PALETTE.navy}`,
                  borderRadius: "8px",
                  padding: "0.6rem 0.9rem",
                  fontWeight: 600,
                }}
              >
                {t(locale, "guest.callCoordinator")}
              </a>
            )}
            {isMockTransport && (
              <button
                type="button"
                className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
                onClick={() => handleScenarioChange("normal")}
                style={{
                  background: PALETTE.navy,
                  color: "#FFFFFF",
                  minHeight: "44px",
                  padding: "0.65rem 1rem",
                  borderRadius: "8px",
                  border: "none",
                  cursor: "pointer",
                }}
              >
                {t(locale, "common.resetMock")}
              </button>
            )}
          </div>
        </section>
      </main>
    );
  }

  const currentStepIdx = view ? WARM_WAIT_STEPS.indexOf(view.readinessState) : 0;
  const allInbox = inboxItems.length > 0 ? inboxItems : (view?.inbox ?? []);
  const visibleInbox = allInbox.filter((entry) => !entry.suppressed);
  const suppressedCount = allInbox.filter((entry) => entry.suppressed).length;
  const canProceedToGate =
    Boolean(view?.approachInstruction) &&
    view?.readinessState === "VEHICLE_AT_MEETING_POINT" &&
    Boolean(view?.meetingPoint);

  const hasExplicitOutdoorWait =
    Boolean(view?.outdoorApproachTimestamp) &&
    !Number.isNaN(Date.parse(view?.outdoorApproachTimestamp ?? "")) &&
    view?.actualOutdoorWaitMin !== null &&
    view?.actualOutdoorWaitMin !== undefined &&
    view.actualOutdoorWaitMin >= 0;

  return (
    <main
      className="min-h-screen p-4"
      style={{ background: PALETTE.ivory, color: PALETTE.navy, padding: "1rem" }}
    >
      {isMockTransport && (
        <div
          style={{
            maxWidth: "30rem",
            margin: "0 auto 0.75rem",
            display: "flex",
            flexWrap: "wrap",
            gap: "0.4rem",
            alignItems: "center",
            fontSize: "0.8rem",
          }}
        >
          <strong>{t(locale, "common.localMockDouble")}:</strong>
          {(
            [
              "normal",
              "driver_arrived",
              "reassigned_suppress_old_inbox",
              "offline_then_reconcile",
              "session_expired_401",
              "guest_wrong_scope_403",
            ] as MockScenario[]
          ).map((sc) => (
            <button
              key={sc}
              type="button"
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              onClick={() => handleScenarioChange(sc)}
              style={{
                minHeight: "44px",
                padding: "0.25rem 0.55rem",
                borderRadius: "6px",
                border: `1px solid ${scenario === sc ? PALETTE.navy : "#C7C2B6"}`,
                background: scenario === sc ? PALETTE.navy : "#FFFFFF",
                color: scenario === sc ? "#FFFFFF" : PALETTE.navy,
                cursor: "pointer",
              }}
            >
              {sc}
            </button>
          ))}
        </div>
      )}

      <article style={cardStyle} aria-label={t(locale, "guest.title")}>
        <header
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.5rem",
            marginBottom: "0.75rem",
          }}
        >
          <div style={{ minWidth: 0 }}>
            <span
              style={{
                fontSize: "0.75rem",
                textTransform: "uppercase",
                letterSpacing: "0.06em",
                color: PALETTE.saffron,
                fontWeight: 700,
              }}
            >
              {t(locale, "guest.warmWait")}
            </span>
            <h1 style={{ fontSize: "1.3rem", fontWeight: 700, margin: "0.15rem 0 0" }}>
              {view
                ? `${view.familyName} ${t(locale, "guest.familySuffix")}`
                : t(locale, "common.loading")}
            </h1>
          </div>

          <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
            {view && (
              <span
                style={{
                  background: view.isMock ? "#EFE7D6" : "#E8F5F0",
                  color: view.isMock ? PALETTE.navy : PALETTE.emerald,
                  fontSize: "0.7rem",
                  fontWeight: 700,
                  padding: "0.2rem 0.45rem",
                  borderRadius: "999px",
                }}
              >
                {t(locale, view.isMock ? "common.mockBadge" : "common.liveBadge")}
              </span>
            )}
            <button
              type="button"
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              onClick={() => setLocale((prev) => (prev === "en" ? "hi" : "en"))}
              aria-label={t(locale, "common.toggleLanguage")}
              style={{
                border: `1px solid ${PALETTE.navy}`,
                background: "#FFFFFF",
                color: PALETTE.navy,
                borderRadius: "6px",
                minHeight: "44px",
                padding: "0.3rem 0.65rem",
                fontSize: "0.8rem",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {locale === "en" ? "हिन्दी" : "English"}
            </button>
          </div>
        </header>

        <p style={{ fontSize: "0.8rem", color: "#52606D", margin: "0 0 0.75rem" }}>
          {t(locale, "common.lastSync")}: {formatIst(view?.lastSyncAt ?? null)} IST
          {clientAgeSec !== null ? ` (${clientAgeSec}${t(locale, "common.secAgo")})` : ""} ·{" "}
          {t(locale, "common.rev")} {view?.revision ?? "-"}
        </p>

        {(isOffline || syncTimedOut) && (
          <div
            role="status"
            style={{
              background: "#FDF3D7",
              borderLeft: `4px solid ${PALETTE.amber}`,
              padding: "0.65rem 0.75rem",
              borderRadius: "6px",
              marginBottom: "0.75rem",
              fontSize: "0.85rem",
            }}
          >
            <p style={{ margin: "0 0 0.45rem", fontWeight: 600 }}>{t(locale, "guest.staleFeed")}</p>
            <button
              type="button"
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              onClick={() => void refreshAndReconcile(undefined, true)}
              style={{
                background: PALETTE.navy,
                color: "#FFFFFF",
                border: "none",
                borderRadius: "6px",
                minHeight: "44px",
                padding: "0.45rem 0.85rem",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {t(locale, "common.retryReconcile")}
            </button>
          </div>
        )}

        {reconciledAlert && (
          <div
            role="alert"
            style={{
              background: "#E8F5F0",
              borderLeft: `4px solid ${PALETTE.emerald}`,
              padding: "0.65rem 0.75rem",
              borderRadius: "6px",
              marginBottom: "0.75rem",
              fontSize: "0.85rem",
            }}
          >
            <p style={{ margin: "0 0 0.45rem", fontWeight: 700 }}>
              {t(locale, "common.reconciledAlert")}
            </p>
            <button
              type="button"
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              onClick={() => setReconciledAlert(false)}
              style={{
                background: PALETTE.emerald,
                color: "#FFFFFF",
                border: "none",
                borderRadius: "6px",
                minHeight: "44px",
                padding: "0.45rem 0.85rem",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {t(locale, "common.acknowledgeUpdate")}
            </button>
          </div>
        )}

        {readinessConflict && (
          <div
            role="alert"
            style={{
              background: "#FBE9E9",
              borderLeft: `4px solid ${PALETTE.red}`,
              padding: "0.65rem 0.75rem",
              borderRadius: "6px",
              marginBottom: "0.75rem",
              fontSize: "0.85rem",
            }}
          >
            {t(locale, "guest.readinessConflict")}
          </div>
        )}

        {canProceedToGate && view ? (
          <section
            role="status"
            style={{
              background: "#E8F5F0",
              border: `2px solid ${PALETTE.emerald}`,
              borderRadius: "12px",
              padding: "0.9rem",
              marginBottom: "1rem",
            }}
          >
            <h2 style={{ margin: "0 0 0.45rem", color: PALETTE.emerald, fontSize: "1.05rem" }}>
              {t(locale, "guest.status.approach_meeting_point")}
            </h2>
            <dl style={{ margin: 0, display: "grid", gap: "0.3rem", fontSize: "0.95rem" }}>
              <div>
                <strong>{t(locale, "guest.gate")}:</strong> {view.meetingPoint}
              </div>
              <div>
                <strong>{t(locale, "guest.vehicle")}:</strong> {view.vehicleLabel ?? "—"} (
                {view.registration ?? "—"})
              </div>
              <div>
                <strong>{t(locale, "guest.driver")}:</strong> {view.driverName ?? "—"}
              </div>
            </dl>
          </section>
        ) : (
          <section
            style={{
              background: PALETTE.ivory,
              borderLeft: `4px solid ${PALETTE.saffron}`,
              borderRadius: "10px",
              padding: "0.9rem",
              marginBottom: "1rem",
            }}
          >
            {view?.etaMinutes !== null && view?.etaMinutes !== undefined && (
              <div style={{ fontWeight: 700, fontSize: "1.05rem", marginBottom: "0.35rem" }}>
                {t(locale, "guest.etaPrefix")} ~{view.etaMinutes} {t(locale, "guest.minutes")}
              </div>
            )}
            <p style={{ margin: 0, lineHeight: 1.5 }}>
              {t(locale, view?.messageKey ?? "guest.status.wait_indoors")}
            </p>
          </section>
        )}

        {(hasExplicitOutdoorWait ||
          (view?.readinessToPickupWaitMin !== null &&
            view?.readinessToPickupWaitMin !== undefined)) && (
          <div
            style={{
              background: PALETTE.ivory,
              borderRadius: "8px",
              padding: "0.55rem 0.75rem",
              marginBottom: "0.9rem",
              fontSize: "0.85rem",
            }}
          >
            <strong>
              {t(
                locale,
                hasExplicitOutdoorWait ? "guest.actualOutdoorWait" : "guest.readinessWait"
              )}
              :
            </strong>{" "}
            {hasExplicitOutdoorWait
              ? view?.actualOutdoorWaitMin
              : view?.readinessToPickupWaitMin}{" "}
            {t(locale, "guest.minutes")}
          </div>
        )}

        <ol
          aria-label={t(locale, "guest.warmWait")}
          style={{
            listStyle: "none",
            padding: 0,
            margin: "0 0 1rem",
            display: "grid",
            gap: "0.35rem",
          }}
        >
          {WARM_WAIT_STEPS.map((step, idx) => {
            const active = idx === currentStepIdx;
            const completed = idx < currentStepIdx;
            return (
              <li
                key={step}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "0.5rem",
                  fontSize: "0.85rem",
                  fontWeight: active ? 700 : 400,
                  color: active ? PALETTE.navy : completed ? PALETTE.emerald : "#7B8794",
                }}
              >
                <span aria-hidden="true">{completed ? "✓" : active ? "●" : "○"}</span>
                <span>{t(locale, `guest.step.${step}`)}</span>
              </li>
            );
          })}
        </ol>

        <div style={{ display: "grid", gap: "0.6rem", marginBottom: "1rem" }}>
          <button
            type="button"
            className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
            disabled={
              inFlight ||
              isOffline ||
              reconciledAlert ||
              view?.readinessState === "READY_FOR_PICKUP" ||
              view?.readinessState === "PICKED_UP"
            }
            onClick={() => void submitReadiness("READY")}
            style={{
              width: "100%",
              minHeight: "48px",
              background:
                isOffline || reconciledAlert
                  ? "#9AA5B1"
                  : view?.readinessState === "READY_FOR_PICKUP"
                    ? PALETTE.emerald
                    : PALETTE.navy,
              color: "#FFFFFF",
              border: "none",
              borderRadius: "10px",
              padding: "0.9rem 1rem",
              fontSize: "1rem",
              fontWeight: 700,
              cursor: inFlight || isOffline || reconciledAlert ? "not-allowed" : "pointer",
            }}
          >
            {view?.readinessState === "READY_FOR_PICKUP"
              ? `✓ ${t(locale, "guest.readyConfirmed")}`
              : t(locale, "guest.confirmReady")}
          </button>

          <div style={{ display: "flex", gap: "0.6rem" }}>
            <button
              type="button"
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              disabled={inFlight || isOffline || reconciledAlert || view?.assistanceRequested}
              onClick={() => void submitReadiness("NEEDS_ASSISTANCE")}
              style={{
                flex: 1,
                minHeight: "44px",
                background: view?.assistanceRequested ? "#FDF3D7" : "#FFFFFF",
                color: isOffline ? "#9AA5B1" : PALETTE.navy,
                border: `1px solid ${isOffline ? "#C7C2B6" : PALETTE.saffron}`,
                borderRadius: "8px",
                padding: "0.7rem 0.6rem",
                fontWeight: 600,
                cursor: inFlight || isOffline || reconciledAlert ? "not-allowed" : "pointer",
              }}
            >
              {view?.assistanceRequested
                ? t(locale, "guest.assistanceSent")
                : t(locale, "guest.needsAssistance")}
            </button>

            <a
              href={`tel:${coordinatorContact ?? view?.coordinatorContact ?? ""}`}
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              style={{
                flex: 1,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                minHeight: "44px",
                textDecoration: "none",
                background: "#FFFFFF",
                color: PALETTE.navy,
                border: `1px solid ${PALETTE.navy}`,
                borderRadius: "8px",
                padding: "0.7rem 0.6rem",
                fontWeight: 600,
              }}
            >
              {t(locale, "guest.callCoordinator")}
            </a>
          </div>
        </div>

        <section style={{ borderTop: "1px solid #E2DED5", paddingTop: "0.75rem" }}>
          <h2 style={{ fontSize: "0.9rem", fontWeight: 700, margin: "0 0 0.45rem" }}>
            {t(locale, "guest.inboxTitle")}
          </h2>
          {visibleInbox.length === 0 ? (
            <p style={{ fontSize: "0.85rem", color: "#52606D", margin: 0 }}>
              {t(locale, "guest.inboxEmpty")}
            </p>
          ) : (
            <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "0.4rem" }}>
              {visibleInbox.map((item) => (
                <li
                  key={item.logicalMessageId}
                  style={{
                    background: PALETTE.ivory,
                    padding: "0.5rem 0.65rem",
                    borderRadius: "8px",
                    fontSize: "0.82rem",
                  }}
                >
                  <div>{t(locale, item.messageKey)}</div>
                  <div style={{ color: "#616E7C", fontSize: "0.75rem" }}>
                    {t(locale, "common.rev")} {item.revision} · {formatIst(item.createdAt)} IST
                  </div>
                </li>
              ))}
            </ul>
          )}
          {nextCursor && (
            <button
              type="button"
              disabled={inFlight}
              onClick={() => void loadEarlierInbox()}
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              style={{
                marginTop: "0.55rem",
                width: "100%",
                minHeight: "44px",
                background: "#FFFFFF",
                color: PALETTE.navy,
                border: "1px solid #C7C2B6",
                borderRadius: "8px",
                padding: "0.45rem 0.7rem",
                fontWeight: 600,
                fontSize: "0.85rem",
                cursor: inFlight ? "not-allowed" : "pointer",
              }}
            >
              {t(locale, "guest.loadEarlier")}
            </button>
          )}
          {suppressedCount > 0 && (
            <p style={{ fontSize: "0.75rem", color: "#7B8794", marginTop: "0.4rem" }}>
              {t(locale, "guest.suppressedLabel")} ({suppressedCount})
            </p>
          )}
        </section>
      </article>
    </main>
  );
}
