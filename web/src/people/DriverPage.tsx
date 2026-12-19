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
  DriverAction,
  DriverView,
  IssueKind,
  Locale,
  MockScenario,
  ScopedSession,
} from "./types";

export interface DriverPageProps {
  transport?: PeopleTransport;
  initialLocale?: Locale;
  initialToken?: string;
}

const PALETTE = {
  ivory: "#F8F6F1",
  navy: "#14283F",
  saffron: "#D89532",
  emerald: "#17866B",
  amber: "#E4A11B",
  red: "#C94444",
};

const ISSUE_KINDS: IssueKind[] = [
  "BREAKDOWN",
  "TRAFFIC_BLOCK",
  "WRONG_GATE",
  "GUEST_DELAY",
  "ASSISTANCE_NEEDED",
  "OTHER",
];

const STALE_CLIENT_SYNC_MS = 30000;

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

interface ConflictDiff {
  revision: number;
  gateChangedTo?: string | null;
  stateChangedTo?: string | null;
}

export function DriverPage({
  transport = defaultMockPeopleClient,
  initialLocale = "en",
  initialToken,
}: DriverPageProps = {}) {
  const [locale, setLocale] = useState<Locale>(initialLocale);
  const [session, setSession] = useState<ScopedSession | null>(null);
  const [view, setView] = useState<DriverView | null>(null);
  const [inFlight, setInFlight] = useState(false);
  const [conflictError, setConflictError] = useState<string | null>(null);
  const [conflictDiff, setConflictDiff] = useState<ConflictDiff | null>(null);
  const [networkOffline, setNetworkOffline] = useState(false);
  const [reconciledAlert, setReconciledAlert] = useState(false);
  const [authError, setAuthError] = useState<{ code: number; message: string } | null>(null);
  const [issueOpen, setIssueOpen] = useState(false);
  const [issueKind, setIssueKind] = useState<IssueKind>("BREAKDOWN");
  const [issueText, setIssueText] = useState("");
  const [scenario, setScenario] = useState<MockScenario>("normal");
  const [lastClientSyncMs, setLastClientSyncMs] = useState<number | null>(null);

  const browserOnline = useOnlineStatus();
  const wasOfflineRef = useRef(false);
  const reconcileInFlightRef = useRef(false);
  const actionInFlightRef = useRef(false);
  const tokenRef = useRef<string | null>(initialToken ?? null);
  const preOfflineSnapshotRef = useRef<{
    revision: number;
    runVersion: number | null;
    meetingPoint: string | null;
    state: string | null;
  } | null>(null);

  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const isMockTransport = transport instanceof MockPeopleApi;
  const isCompleted = view?.state === "COMPLETED";
  const isOffline = !browserOnline || networkOffline || Boolean(view?.staleFeed);
  const nowMs = useNowTick(!isCompleted && !authError, 5000);

  useEffect(() => {
    if (isOffline && !wasOfflineRef.current && view) {
      wasOfflineRef.current = true;
      preOfflineSnapshotRef.current = {
        revision: view.revision,
        runVersion: view.runVersion,
        meetingPoint: view.meetingPoint,
        state: view.state,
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
        const token = tokenRef.current ?? (isMockTransport ? "drv-d1" : "");
        if (!token) {
          if (mountedRef.current) {
            setAuthError({ code: 401, message: "Session expired" });
          }
          return;
        }
        const nextSession = await transport.exchangeSession(token, { signal });
        if (!mountedRef.current) return;
        setSession(nextSession);
        const data = (await transport.getPickup(nextSession, { signal })) as DriverView;
        if (!mountedRef.current) return;
        setView(data);
        setLastClientSyncMs(Date.now());
        setAuthError(null);
        setNetworkOffline(Boolean(data.staleFeed));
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
        const [latest] = await Promise.all([
          transport.getPickup(session, { signal }) as Promise<DriverView>,
          transport.getInbox(session, null, { signal }).catch(() => null),
        ]);
        if (!mountedRef.current) return true;

        const prev = preOfflineSnapshotRef.current;
        if (wasOfflineRef.current && !latest.staleFeed && prev) {
          const changed =
            latest.revision !== prev.revision ||
            latest.runVersion !== prev.runVersion ||
            latest.meetingPoint !== prev.meetingPoint ||
            latest.state !== prev.state;
          if (changed) {
            setReconciledAlert(true);
          }
          wasOfflineRef.current = false;
          preOfflineSnapshotRef.current = null;
        }

        setView(latest);
        if (!latest.staleFeed) {
          setLastClientSyncMs(Date.now());
        }
        setNetworkOffline(Boolean(latest.staleFeed));
        setAuthError(null);
        return !latest.staleFeed;
      } catch (err) {
        if (isAbortError(err) || !mountedRef.current) return true;
        if (err instanceof PeopleApiError) {
          if (err.statusCode === 401 || err.statusCode === 403 || err.statusCode === 404) {
            setAuthError({ code: err.statusCode, message: err.message });
            return false;
          }
          setNetworkOffline(true);
          return err.retryAfterSec
            ? { ok: false, retryAfterMs: err.retryAfterSec * 1000 }
            : false;
        }
        setNetworkOffline(true);
        return false;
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
    Boolean(session) && !authError && !isCompleted && browserOnline,
    3000,
    15000,
    30000
  );

  async function dispatchAction(
    action: DriverAction,
    extra?: {
      groupId?: string;
      meetingPoint?: string;
      issueKind?: IssueKind;
      issueReason?: string;
      handoffNote?: string;
    }
  ) {
    if (
      !session ||
      !view ||
      !view.runId ||
      view.runVersion === null ||
      inFlight ||
      actionInFlightRef.current ||
      isOffline ||
      Boolean(conflictError)
    ) {
      return;
    }
    actionInFlightRef.current = true;
    const previousSnapshot = view;
    setInFlight(true);
    setConflictError(null);
    setConflictDiff(null);
    setReconciledAlert(false);
    try {
      const updated = await transport.postRunAction(session, view.runId, {
        action,
        runVersion: view.runVersion,
        expectedRevision: view.revision,
        idempotencyKey: createIdempotencyKey(`drv-${action.toLowerCase()}`),
        groupId: extra?.groupId,
        meetingPoint: extra?.meetingPoint,
        issueKind: extra?.issueKind,
        issueReason: extra?.issueReason,
        handoffNote: extra?.handoffNote,
      });
      if (!mountedRef.current) return;
      setView(updated);
      setLastClientSyncMs(Date.now());
      setNetworkOffline(false);
    } catch (err) {
      if (isAbortError(err) || !mountedRef.current) return;
      if (err instanceof PeopleApiError) {
        if (err.statusCode === 409) {
          setConflictError(t(locale, "driver.staleConflict"));
          const latest = (await transport.getPickup(session).catch(() => null)) as DriverView | null;
          if (latest && mountedRef.current) {
            setView(latest);
            setLastClientSyncMs(Date.now());
            setConflictDiff({
              revision: latest.revision,
              gateChangedTo:
                latest.meetingPoint !== previousSnapshot.meetingPoint ? latest.meetingPoint : null,
              stateChangedTo: latest.state !== previousSnapshot.state ? latest.state : null,
            });
          }
        } else if (err.statusCode === 401 || err.statusCode === 403) {
          setAuthError({ code: err.statusCode, message: err.message });
        } else if (err.retryable) {
          setNetworkOffline(true);
        } else {
          setConflictError(err.message);
        }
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
    setConflictError(null);
    setConflictDiff(null);
    setAuthError(null);
    setReconciledAlert(false);
    if (!session) {
      void bootstrap();
    } else {
      void refreshAndReconcile();
    }
  }

  const clientAgeSec =
    lastClientSyncMs !== null ? Math.max(0, Math.floor((nowMs - lastClientSyncMs) / 1000)) : null;
  const syncTimedOut =
    !isCompleted && lastClientSyncMs !== null && nowMs - lastClientSyncMs >= STALE_CLIENT_SYNC_MS;

  if (authError) {
    const expired = authError.code === 401;
    return (
      <main
        className="min-h-screen p-4"
        style={{ background: PALETTE.ivory, color: PALETTE.navy, padding: "1.25rem" }}
      >
        <section style={cardStyle} aria-live="polite">
          <h1 style={{ fontSize: "1.25rem", fontWeight: 700, marginBottom: "0.5rem" }}>
            {t(locale, expired ? "common.expiredTitle" : "common.forbiddenTitle")}
          </h1>
          <p style={{ marginBottom: "1rem", lineHeight: 1.5 }}>
            {t(locale, expired ? "common.expiredBody" : "common.forbiddenBody")}
          </p>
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
        </section>
      </main>
    );
  }

  const primaryAction = view?.nextLegalAction ?? null;
  const unresolvedPooled =
    (view?.groups.length ?? 0) > 1 &&
    (view?.groups.some((g) => !g.boarded && !g.noShow) ?? false);
  const blockedByActiveIssue =
    primaryAction === "COMPLETE" &&
    (view?.issueStatus === "PENDING_COORDINATOR_ACK" || Boolean(view?.coordinatorAckRequired));

  const canSubmitPrimary =
    Boolean(primaryAction) &&
    !inFlight &&
    !isOffline &&
    !reconciledAlert &&
    !conflictError &&
    !blockedByActiveIssue &&
    !(primaryAction === "BOARD_GROUP" && unresolvedPooled);

  const navQuery = encodeURIComponent(view?.meetingPoint ?? "New Delhi Railway Station");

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
              "offline_then_reconcile",
              "stale_409",
              "driver_issue_handoff",
              "pooled_partial_no_show",
              "expired_401",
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

      <article style={cardStyle} aria-label={t(locale, "driver.title")}>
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
              {t(locale, "driver.nextPickup")}
            </span>
            <h1 style={{ fontSize: "1.25rem", fontWeight: 700, margin: "0.15rem 0 0" }}>
              {view?.cabLabel ?? t(locale, "common.loading")}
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
              aria-label={t(locale, "common.toggleLanguage")}
              onClick={() => setLocale((prev) => (prev === "en" ? "hi" : "en"))}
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
              {locale === "en" ? "हिन्दी" : "EN"}
            </button>
          </div>
        </header>

        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.5rem",
            alignItems: "center",
            marginBottom: "0.85rem",
            fontSize: "0.85rem",
          }}
        >
          <span
            style={{
              background: PALETTE.navy,
              color: "#FFFFFF",
              padding: "0.2rem 0.55rem",
              borderRadius: "6px",
              fontWeight: 600,
            }}
          >
            {view?.state ?? "—"}
          </span>
          {view?.rosterLocked && (
            <span
              style={{
                background: PALETTE.emerald,
                color: "#FFFFFF",
                padding: "0.2rem 0.55rem",
                borderRadius: "6px",
                fontWeight: 600,
              }}
            >
              {t(locale, "driver.rosterLocked")}
            </span>
          )}
          <span style={{ color: "#52606D" }}>
            {t(locale, "common.lastSync")}: {formatIst(view?.lastSyncAt ?? null)} IST
            {clientAgeSec !== null ? ` (${clientAgeSec}${t(locale, "common.secAgo")})` : ""} ·{" "}
            {t(locale, "common.rev")} {view?.revision ?? "-"}
          </span>
        </div>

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
            <p style={{ margin: "0 0 0.45rem", fontWeight: 600 }}>{t(locale, "driver.offline")}</p>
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

        {conflictError && (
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
            <p style={{ margin: "0 0 0.45rem", fontWeight: 700 }}>{conflictError}</p>
            {conflictDiff && (
              <ul style={{ margin: "0 0 0.5rem", paddingLeft: "1.1rem", fontSize: "0.8rem" }}>
                <li>
                  {t(locale, "driver.diffRev")}: {conflictDiff.revision}
                </li>
                {conflictDiff.gateChangedTo && (
                  <li>
                    {t(locale, "driver.diffGate")}: <strong>{conflictDiff.gateChangedTo}</strong>
                  </li>
                )}
                {conflictDiff.stateChangedTo && (
                  <li>
                    {t(locale, "driver.diffState")}: <strong>{conflictDiff.stateChangedTo}</strong>
                  </li>
                )}
              </ul>
            )}
            <button
              type="button"
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              onClick={() => {
                setConflictError(null);
                setConflictDiff(null);
                void refreshAndReconcile();
              }}
              style={{
                background: PALETTE.red,
                color: "#FFFFFF",
                border: "none",
                borderRadius: "6px",
                minHeight: "44px",
                padding: "0.45rem 0.85rem",
                cursor: "pointer",
                fontWeight: 600,
              }}
            >
              {t(locale, "common.acknowledgeUpdate")}
            </button>
          </div>
        )}

        {view?.coordinatorAckRequired && (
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
            <strong>{t(locale, "driver.coordinatorAckRequired")}</strong>
            {view.issueKind && (
              <div style={{ marginTop: "0.2rem", fontSize: "0.8rem" }}>
                {t(locale, `driver.issueKind.${view.issueKind}`)}
                {view.issueReported ? ` — ${view.issueReported}` : ""}
              </div>
            )}
            {view.handoffNote && (
              <div style={{ marginTop: "0.2rem", fontSize: "0.8rem" }}>{view.handoffNote}</div>
            )}
          </div>
        )}

        {view?.issueStatus === "HANDED_OFF" && (
          <div
            role="status"
            style={{
              background: "#E8F5F0",
              borderLeft: `4px solid ${PALETTE.emerald}`,
              padding: "0.65rem 0.75rem",
              borderRadius: "6px",
              marginBottom: "0.75rem",
              fontSize: "0.85rem",
            }}
          >
            <strong>{t(locale, "driver.handoffRecorded")}</strong>
            {view.handoffTargetCabId && (
              <div style={{ marginTop: "0.2rem", fontSize: "0.8rem" }}>
                {t(locale, "driver.handoffTarget")}: {view.handoffTargetCabId}
              </div>
            )}
            {view.handoffNote && (
              <div style={{ marginTop: "0.2rem", fontSize: "0.8rem" }}>{view.handoffNote}</div>
            )}
          </div>
        )}

        <section
          style={{
            background: PALETTE.ivory,
            borderRadius: "10px",
            padding: "0.8rem",
            marginBottom: "0.9rem",
          }}
        >
          <div style={{ fontWeight: 700, fontSize: "1rem", marginBottom: "0.25rem" }}>
            {view?.meetingPoint ?? "—"} · {formatIst(view?.departure ?? null)} IST
          </div>
          <div style={{ fontSize: "0.9rem", color: "#334E68", marginBottom: "0.65rem" }}>
            {view?.totalPeople ?? 0} {t(locale, "driver.passengers")} · {view?.totalBags ?? 0}{" "}
            {t(locale, "driver.bags")}
          </div>

          <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "0.5rem" }}>
            {view?.groups.map((grp) => (
              <li
                key={grp.groupId}
                style={{
                  background: "#FFFFFF",
                  border: "1px solid #E2DED5",
                  borderRadius: "8px",
                  padding: "0.6rem 0.7rem",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: "0.5rem",
                  }}
                >
                  <div>
                    <strong>{grp.familyName}</strong> · {grp.people}p / {grp.bags}b ·{" "}
                    {grp.meetingPoint}
                    {grp.assistanceNeeds && (
                      <span
                        style={{
                          marginLeft: "0.4rem",
                          color: PALETTE.saffron,
                          fontSize: "0.75rem",
                          fontWeight: 700,
                        }}
                      >
                        • {t(locale, "driver.assistanceTag")}
                      </span>
                    )}
                  </div>
                  {grp.boarded && (
                    <span style={{ color: PALETTE.emerald, fontWeight: 700, fontSize: "0.8rem" }}>
                      ✓ {t(locale, "driver.boarded")}
                    </span>
                  )}
                  {grp.noShow && (
                    <span style={{ color: PALETTE.red, fontWeight: 700, fontSize: "0.8rem" }}>
                      {t(locale, "driver.noShow")}
                    </span>
                  )}
                </div>

                {view.state === "ARRIVED" && !grp.boarded && !grp.noShow && (
                  <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.5rem" }}>
                    <button
                      type="button"
                      className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
                      disabled={inFlight || isOffline || Boolean(conflictError)}
                      onClick={() => void dispatchAction("BOARD_GROUP", { groupId: grp.groupId })}
                      style={{
                        flex: 1,
                        background: isOffline || conflictError ? "#9AA5B1" : PALETTE.emerald,
                        color: "#FFFFFF",
                        border: "none",
                        borderRadius: "6px",
                        minHeight: "44px",
                        padding: "0.5rem 0.65rem",
                        fontWeight: 600,
                        cursor: inFlight || isOffline || conflictError ? "not-allowed" : "pointer",
                      }}
                    >
                      {t(locale, "driver.boarded")}
                    </button>
                    <button
                      type="button"
                      className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
                      disabled={inFlight || isOffline || Boolean(conflictError)}
                      onClick={() => void dispatchAction("MARK_NO_SHOW", { groupId: grp.groupId })}
                      style={{
                        background: "#FFFFFF",
                        color: PALETTE.red,
                        border: `1px solid ${PALETTE.red}`,
                        borderRadius: "6px",
                        minHeight: "44px",
                        padding: "0.5rem 0.65rem",
                        fontWeight: 600,
                        cursor: inFlight || isOffline || conflictError ? "not-allowed" : "pointer",
                      }}
                    >
                      {t(locale, "driver.action.MARK_NO_SHOW")}
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
          {view?.state === "ARRIVED" && unresolvedPooled && (
            <p style={{ fontSize: "0.8rem", color: "#52606D", margin: "0.55rem 0 0" }}>
              {t(locale, "driver.pooledHint")}
            </p>
          )}
          {blockedByActiveIssue && (
            <p style={{ fontSize: "0.8rem", color: PALETTE.red, margin: "0.55rem 0 0", fontWeight: 600 }}>
              {t(locale, "driver.completeBlockedIssue")}
            </p>
          )}
        </section>

        {primaryAction ? (
          <button
            type="button"
            className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
            disabled={!canSubmitPrimary}
            onClick={() =>
              void dispatchAction(
                primaryAction,
                primaryAction === "ARRIVE"
                  ? { meetingPoint: view?.groups[0]?.meetingPoint ?? "Gate 2" }
                  : undefined
              )
            }
            style={{
              width: "100%",
              minHeight: "48px",
              background: canSubmitPrimary ? PALETTE.navy : "#9AA5B1",
              color: "#FFFFFF",
              border: "none",
              borderRadius: "10px",
              padding: "0.9rem 1rem",
              fontSize: "1.05rem",
              fontWeight: 700,
              cursor: canSubmitPrimary ? "pointer" : "not-allowed",
              marginBottom: "0.75rem",
            }}
          >
            {inFlight ? "..." : t(locale, `driver.action.${primaryAction}`)}
          </button>
        ) : (
          <div
            style={{
              textAlign: "center",
              padding: "0.75rem",
              background: "#E8F5F0",
              color: PALETTE.emerald,
              borderRadius: "10px",
              fontWeight: 700,
              marginBottom: "0.75rem",
            }}
          >
            {t(locale, "driver.completed")}
          </div>
        )}

        <div style={{ display: "flex", gap: "0.6rem" }}>
          <a
            href={`https://maps.google.com/?q=${navQuery}`}
            target="_blank"
            rel="noopener noreferrer"
            className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
            style={{
              flex: 1,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              minHeight: "44px",
              textDecoration: "none",
              border: `1px solid ${PALETTE.navy}`,
              color: PALETTE.navy,
              borderRadius: "8px",
              padding: "0.6rem",
              fontWeight: 600,
              fontSize: "0.9rem",
            }}
          >
            {t(locale, "driver.openNav")}
          </a>
          <button
            type="button"
            disabled={isOffline || isCompleted}
            className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
            onClick={() => setIssueOpen((o) => !o)}
            style={{
              flex: 1,
              minHeight: "44px",
              background: "#FFFFFF",
              border: `1px solid ${isOffline || isCompleted ? "#9AA5B1" : PALETTE.red}`,
              color: isOffline || isCompleted ? "#9AA5B1" : PALETTE.red,
              borderRadius: "8px",
              padding: "0.6rem",
              fontWeight: 600,
              fontSize: "0.9rem",
              cursor: isOffline || isCompleted ? "not-allowed" : "pointer",
            }}
          >
            {t(locale, "driver.action.REPORT_ISSUE")}
          </button>
        </div>

        {issueOpen && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (isOffline) return;
              const summary = issueText.trim() || t(locale, `driver.issueKind.${issueKind}`);
              void dispatchAction("REPORT_ISSUE", {
                issueKind,
                issueReason: summary,
                handoffNote: summary,
              });
              setIssueText("");
              setIssueOpen(false);
            }}
            style={{ marginTop: "0.75rem", display: "grid", gap: "0.5rem" }}
          >
            <label style={{ display: "grid", gap: "0.25rem", fontSize: "0.85rem", fontWeight: 600 }}>
              {t(locale, "driver.issueKindLabel")}
              <select
                value={issueKind}
                onChange={(e) => setIssueKind(e.target.value as IssueKind)}
                style={{
                  minHeight: "44px",
                  padding: "0.45rem",
                  borderRadius: "8px",
                  border: "1px solid #C7C2B6",
                  background: "#FFFFFF",
                  color: PALETTE.navy,
                }}
              >
                {ISSUE_KINDS.map((k) => (
                  <option key={k} value={k}>
                    {t(locale, `driver.issueKind.${k}`)}
                  </option>
                ))}
              </select>
            </label>
            <textarea
              rows={2}
              value={issueText}
              onChange={(e) => setIssueText(e.target.value)}
              placeholder={t(locale, "driver.issuePromptPlaceholder")}
              style={{
                width: "100%",
                padding: "0.55rem",
                borderRadius: "8px",
                border: "1px solid #C7C2B6",
                fontFamily: "inherit",
              }}
            />
            <button
              type="submit"
              className="min-h-[44px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              disabled={inFlight || isOffline}
              style={{
                minHeight: "44px",
                background: PALETTE.red,
                color: "#FFFFFF",
                border: "none",
                borderRadius: "8px",
                padding: "0.6rem",
                fontWeight: 700,
                cursor: "pointer",
              }}
            >
              {t(locale, "driver.issueSubmit")}
            </button>
          </form>
        )}
      </article>
    </main>
  );
}
