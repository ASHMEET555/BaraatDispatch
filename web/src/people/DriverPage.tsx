import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import {
  PeopleApiError,
  createIdempotencyKey,
  extractAndStripInvitationToken,
  isAbortError,
  useNowTick,
  useVisibilityAwarePolling,
  type PeopleTransport,
} from "./client";
import { t } from "./i18n";
import { MockPeopleApi, defaultMockPeopleClient } from "./mockApi";
import type { DriverAction, DriverView, Locale, MockScenario, ScopedSession } from "./types";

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

const STALE_CLIENT_SYNC_MS = 30000;

const cardStyle: CSSProperties = {
  background: "#FFFFFF",
  color: PALETTE.navy,
  border: "1px solid #D8D4CA",
  borderRadius: "14px",
  padding: "1.1rem",
  maxWidth: "30rem",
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
  const [offlineNotice, setOfflineNotice] = useState(false);
  const [authError, setAuthError] = useState<{ code: number; message: string } | null>(null);
  const [issueOpen, setIssueOpen] = useState(false);
  const [issueText, setIssueText] = useState("");
  const [scenario, setScenario] = useState<MockScenario>("normal");
  const [lastClientSyncMs, setLastClientSyncMs] = useState<number | null>(null);

  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const isMockTransport = transport instanceof MockPeopleApi;
  const isCompleted = view?.state === "COMPLETED";
  const nowMs = useNowTick(!isCompleted && !authError, 5000);

  const bootstrap = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const stripped = extractAndStripInvitationToken();
        const token = initialToken ?? stripped ?? (isMockTransport ? "drv-d1" : "");
        if (!token) {
          if (mountedRef.current) {
            setAuthError({ code: 401, message: t(locale, "common.expiredBody") });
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
        setOfflineNotice(Boolean(data.staleFeed));
      } catch (err) {
        if (isAbortError(err) || !mountedRef.current) return;
        if (
          err instanceof PeopleApiError &&
          (err.statusCode === 401 || err.statusCode === 403 || err.statusCode === 404)
        ) {
          setAuthError({ code: err.statusCode, message: err.message });
        } else {
          setOfflineNotice(true);
        }
      }
    },
    [initialToken, isMockTransport, locale, transport]
  );

  useEffect(() => {
    const controller = new AbortController();
    void bootstrap(controller.signal);
    return () => {
      controller.abort();
    };
  }, [bootstrap]);

  const refresh = useCallback(
    async (signal?: AbortSignal): Promise<boolean> => {
      if (!session) return true;
      try {
        const latest = (await transport.getPickup(session, { signal })) as DriverView;
        if (!mountedRef.current) return true;
        setView(latest);
        if (!latest.staleFeed) {
          setLastClientSyncMs(Date.now());
        }
        setOfflineNotice(Boolean(latest.staleFeed));
        setAuthError(null);
        return !latest.staleFeed;
      } catch (err) {
        if (isAbortError(err) || !mountedRef.current) return true;
        if (err instanceof PeopleApiError) {
          if (err.statusCode === 401 || err.statusCode === 403 || err.statusCode === 404) {
            setAuthError({ code: err.statusCode, message: err.message });
            return false;
          }
          setOfflineNotice(true);
          return false;
        }
        setOfflineNotice(true);
        return false;
      }
    },
    [session, transport]
  );

  // Stop polling once run is COMPLETED; back off on hidden tabs and repeated errors
  useVisibilityAwarePolling(
    refresh,
    Boolean(session) && !authError && !isCompleted,
    3000,
    15000,
    30000
  );

  async function dispatchAction(
    action: DriverAction,
    extra?: { groupId?: string; meetingPoint?: string; issueReason?: string; handoffNote?: string }
  ) {
    if (!session || !view || !view.runId || view.runVersion === null || inFlight) return;
    setInFlight(true);
    setConflictError(null);
    try {
      const updated = await transport.postRunAction(session, view.runId, {
        action,
        runVersion: view.runVersion,
        expectedRevision: view.revision,
        idempotencyKey: createIdempotencyKey(`drv-${action.toLowerCase()}`),
        groupId: extra?.groupId,
        meetingPoint: extra?.meetingPoint,
        issueReason: extra?.issueReason,
        handoffNote: extra?.handoffNote,
      });
      if (!mountedRef.current) return;
      setView(updated);
      setLastClientSyncMs(Date.now());
      setOfflineNotice(false);
    } catch (err) {
      if (isAbortError(err) || !mountedRef.current) return;
      if (err instanceof PeopleApiError) {
        if (err.statusCode === 409) {
          setConflictError(t(locale, "driver.staleConflict"));
          await refresh();
        } else if (err.statusCode === 401 || err.statusCode === 403) {
          setAuthError({ code: err.statusCode, message: err.message });
        } else if (err.retryable) {
          setOfflineNotice(true);
        } else {
          setConflictError(err.message);
        }
      } else {
        setOfflineNotice(true);
      }
    } finally {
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
    setAuthError(null);
    if (!session) {
      void bootstrap();
    } else {
      void refresh();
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
              className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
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
  const canSubmitPrimary =
    Boolean(primaryAction) &&
    !inFlight &&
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
          {(["normal", "offline", "stale_409", "expired_401"] as MockScenario[]).map((sc) => (
            <button
              key={sc}
              type="button"
              className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              onClick={() => handleScenarioChange(sc)}
              style={{
                minHeight: "36px",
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
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.5rem",
            marginBottom: "0.75rem",
          }}
        >
          <div>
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
            {view?.isMock && (
              <span
                style={{
                  background: "#EFE7D6",
                  color: PALETTE.navy,
                  fontSize: "0.7rem",
                  fontWeight: 700,
                  padding: "0.2rem 0.45rem",
                  borderRadius: "999px",
                }}
              >
                {t(locale, "common.mockBadge")}
              </span>
            )}
            <button
              type="button"
              className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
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

        {(offlineNotice || view?.staleFeed || syncTimedOut) && (
          <div
            role="status"
            style={{
              background: "#FDF3D7",
              borderLeft: `4px solid ${PALETTE.amber}`,
              padding: "0.6rem 0.75rem",
              borderRadius: "6px",
              marginBottom: "0.75rem",
              fontSize: "0.85rem",
            }}
          >
            {t(locale, "driver.offline")}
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
            <p style={{ margin: "0 0 0.45rem", fontWeight: 600 }}>{conflictError}</p>
            <button
              type="button"
              className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              onClick={() => {
                setConflictError(null);
                void refresh();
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
              {t(locale, "common.refresh")}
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
            {view.handoffNote && (
              <div style={{ marginTop: "0.25rem", fontSize: "0.8rem" }}>{view.handoffNote}</div>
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
                      className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
                      disabled={inFlight}
                      onClick={() => void dispatchAction("BOARD_GROUP", { groupId: grp.groupId })}
                      style={{
                        flex: 1,
                        background: PALETTE.emerald,
                        color: "#FFFFFF",
                        border: "none",
                        borderRadius: "6px",
                        minHeight: "44px",
                        padding: "0.5rem 0.65rem",
                        fontWeight: 600,
                        cursor: inFlight ? "not-allowed" : "pointer",
                      }}
                    >
                      {t(locale, "driver.boarded")}
                    </button>
                    <button
                      type="button"
                      className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
                      disabled={inFlight}
                      onClick={() => void dispatchAction("MARK_NO_SHOW", { groupId: grp.groupId })}
                      style={{
                        background: "#FFFFFF",
                        color: PALETTE.red,
                        border: `1px solid ${PALETTE.red}`,
                        borderRadius: "6px",
                        minHeight: "44px",
                        padding: "0.5rem 0.65rem",
                        fontWeight: 600,
                        cursor: inFlight ? "not-allowed" : "pointer",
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
        </section>

        {primaryAction ? (
          <button
            type="button"
            className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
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
            className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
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
            className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
            onClick={() => setIssueOpen((o) => !o)}
            style={{
              flex: 1,
              minHeight: "44px",
              background: "#FFFFFF",
              border: `1px solid ${PALETTE.red}`,
              color: PALETTE.red,
              borderRadius: "8px",
              padding: "0.6rem",
              fontWeight: 600,
              fontSize: "0.9rem",
              cursor: "pointer",
            }}
          >
            {t(locale, "driver.action.REPORT_ISSUE")}
          </button>
        </div>

        {issueOpen && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!issueText.trim()) return;
              void dispatchAction("REPORT_ISSUE", {
                issueReason: issueText.trim(),
                handoffNote: issueText.trim(),
              });
              setIssueText("");
              setIssueOpen(false);
            }}
            style={{ marginTop: "0.75rem", display: "grid", gap: "0.5rem" }}
          >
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
              className="focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
              disabled={inFlight || !issueText.trim()}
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
