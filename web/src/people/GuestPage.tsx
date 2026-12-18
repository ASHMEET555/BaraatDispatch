import { useCallback, useEffect, useState, type CSSProperties } from "react";
import {
  PeopleApiError,
  createIdempotencyKey,
  extractAndStripInvitationToken,
  useVisibilityAwarePolling,
  type PeopleTransport,
} from "./client";
import { t } from "./i18n";
import { MockPeopleApi, defaultMockPeopleClient } from "./mockApi";
import type { GuestView, Locale, MockScenario, ReadinessState, ScopedSession } from "./types";

export interface GuestPageProps {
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
  maxWidth: "30rem",
  margin: "0 auto",
  boxShadow: "0 4px 16px rgba(20, 40, 63, 0.06)",
};

function formatIst(iso: string | null): string {
  if (!iso) return "--:--";
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) return iso;
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

export function GuestPage({
  transport = defaultMockPeopleClient,
  initialLocale = "en",
  initialToken,
}: GuestPageProps = {}) {
  const [locale, setLocale] = useState<Locale>(initialLocale);
  const [session, setSession] = useState<ScopedSession | null>(null);
  const [view, setView] = useState<GuestView | null>(null);
  const [inFlight, setInFlight] = useState(false);
  const [offlineNotice, setOfflineNotice] = useState(false);
  const [authError, setAuthError] = useState<{ code: number; message: string } | null>(null);
  const [scenario, setScenario] = useState<MockScenario>("normal");

  const isMockTransport = transport instanceof MockPeopleApi;

  const bootstrap = useCallback(async () => {
    try {
      const stripped = extractAndStripInvitationToken();
      const token = initialToken ?? stripped ?? (isMockTransport ? "gst-g1" : "");
      if (!token) {
        setAuthError({ code: 401, message: t(locale, "common.expiredBody") });
        return;
      }
      const nextSession = await transport.exchangeSession(token);
      setSession(nextSession);
      const pickup = (await transport.getPickup(nextSession)) as GuestView;
      setView(pickup);
      setOfflineNotice(Boolean(pickup.staleFeed));
      setAuthError(null);
    } catch (err) {
      if (
        err instanceof PeopleApiError &&
        (err.statusCode === 401 || err.statusCode === 403 || err.statusCode === 404)
      ) {
        setAuthError({ code: err.statusCode, message: err.message });
      } else {
        setOfflineNotice(true);
      }
    }
  }, [initialToken, isMockTransport, locale, transport]);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  const refresh = useCallback(async () => {
    if (!session) return;
    try {
      const latest = (await transport.getPickup(session)) as GuestView;
      setView(latest);
      setOfflineNotice(Boolean(latest.staleFeed));
      setAuthError(null);
    } catch (err) {
      if (
        err instanceof PeopleApiError &&
        (err.statusCode === 401 || err.statusCode === 403 || err.statusCode === 404)
      ) {
        setAuthError({ code: err.statusCode, message: err.message });
      } else {
        setOfflineNotice(true);
      }
    }
  }, [session, transport]);

  useVisibilityAwarePolling(refresh, Boolean(session) && !authError, 3000, 15000);

  async function submitReadiness(status: "READY" | "NEEDS_ASSISTANCE") {
    if (!session || !view || inFlight) return;
    setInFlight(true);
    try {
      const updated = await transport.postReadiness(session, {
        status,
        expectedRevision: view.revision,
        idempotencyKey: createIdempotencyKey(`gst-${status.toLowerCase()}`),
      });
      setView(updated);
      setOfflineNotice(false);
    } catch (err) {
      if (err instanceof PeopleApiError && err.statusCode === 409) {
        await refresh();
      } else if (
        err instanceof PeopleApiError &&
        (err.statusCode === 401 || err.statusCode === 403)
      ) {
        setAuthError({ code: err.statusCode, message: err.message });
      } else {
        setOfflineNotice(true);
      }
    } finally {
      setInFlight(false);
    }
  }

  function handleScenarioChange(next: MockScenario) {
    if (!isMockTransport) return;
    setScenario(next);
    transport.setScenario(next);
    setAuthError(null);
    void refresh();
  }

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
              onClick={() => handleScenarioChange("normal")}
              style={{
                background: PALETTE.navy,
                color: "#FFFFFF",
                padding: "0.65rem 1rem",
                borderRadius: "8px",
                border: "none",
                cursor: "pointer",
              }}
            >
              Reset local mock session
            </button>
          )}
        </section>
      </main>
    );
  }

  const currentStepIdx = view ? WARM_WAIT_STEPS.indexOf(view.readinessState) : 0;
  const visibleInbox = (view?.inbox ?? []).filter((entry) => !entry.suppressed);
  const suppressedCount = (view?.inbox ?? []).filter((entry) => entry.suppressed).length;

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
          <strong>Local Mock Double:</strong>
          {(["normal", "driver_arrived", "offline", "expired_401", "forbidden_403"] as MockScenario[]).map(
            (sc) => (
              <button
                key={sc}
                type="button"
                onClick={() => handleScenarioChange(sc)}
                style={{
                  padding: "0.25rem 0.5rem",
                  borderRadius: "6px",
                  border: `1px solid ${scenario === sc ? PALETTE.navy : "#C7C2B6"}`,
                  background: scenario === sc ? PALETTE.navy : "#FFFFFF",
                  color: scenario === sc ? "#FFFFFF" : PALETTE.navy,
                  cursor: "pointer",
                }}
              >
                {sc}
              </button>
            )
          )}
        </div>
      )}

      <article style={cardStyle} aria-label={t(locale, "guest.title")}>
        <header
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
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
              {t(locale, "guest.warmWait")}
            </span>
            <h1 style={{ fontSize: "1.3rem", fontWeight: 700, margin: "0.15rem 0 0" }}>
              {view ? `${view.familyName} Family` : "Loading..."}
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
              onClick={() => setLocale((prev) => (prev === "en" ? "hi" : "en"))}
              aria-label="Toggle language"
              style={{
                border: `1px solid ${PALETTE.navy}`,
                background: "#FFFFFF",
                color: PALETTE.navy,
                borderRadius: "6px",
                padding: "0.3rem 0.6rem",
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
          {t(locale, "common.lastSync")}: {formatIst(view?.lastSyncAt ?? null)} IST · rev{" "}
          {view?.revision ?? "-"}
        </p>

        {(offlineNotice || view?.staleFeed) && (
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
            {t(locale, "guest.staleFeed")}
          </div>
        )}

        {/* Approach instruction ONLY when assigned driver confirmed arrival at this group's meeting point */}
        {view?.approachInstruction ? (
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
            <p style={{ margin: 0, lineHeight: 1.5 }}>{t(locale, view?.messageKey ?? "guest.status.wait_indoors")}</p>
          </section>
        )}

        {/* 6-step Warm Wait progression */}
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

        {/* Large keyboard-accessible controls */}
        <div style={{ display: "grid", gap: "0.6rem", marginBottom: "1rem" }}>
          <button
            type="button"
            disabled={inFlight || view?.readinessState === "READY_FOR_PICKUP" || view?.readinessState === "PICKED_UP"}
            onClick={() => void submitReadiness("READY")}
            style={{
              width: "100%",
              background:
                view?.readinessState === "READY_FOR_PICKUP" ? PALETTE.emerald : PALETTE.navy,
              color: "#FFFFFF",
              border: "none",
              borderRadius: "10px",
              padding: "0.95rem 1rem",
              fontSize: "1rem",
              fontWeight: 700,
              cursor: inFlight ? "not-allowed" : "pointer",
            }}
          >
            {view?.readinessState === "READY_FOR_PICKUP"
              ? `✓ ${t(locale, "guest.readyConfirmed")}`
              : t(locale, "guest.confirmReady")}
          </button>

          <div style={{ display: "flex", gap: "0.6rem" }}>
            <button
              type="button"
              disabled={inFlight || view?.assistanceRequested}
              onClick={() => void submitReadiness("NEEDS_ASSISTANCE")}
              style={{
                flex: 1,
                background: view?.assistanceRequested ? "#FDF3D7" : "#FFFFFF",
                color: PALETTE.navy,
                border: `1px solid ${PALETTE.saffron}`,
                borderRadius: "8px",
                padding: "0.75rem 0.6rem",
                fontWeight: 600,
                cursor: inFlight ? "not-allowed" : "pointer",
              }}
            >
              {view?.assistanceRequested
                ? t(locale, "guest.assistanceSent")
                : t(locale, "guest.needsAssistance")}
            </button>

            <a
              href={`tel:${view?.coordinatorContact ?? ""}`}
              style={{
                flex: 1,
                textAlign: "center",
                textDecoration: "none",
                background: "#FFFFFF",
                color: PALETTE.navy,
                border: `1px solid ${PALETTE.navy}`,
                borderRadius: "8px",
                padding: "0.75rem 0.6rem",
                fontWeight: 600,
              }}
            >
              {t(locale, "guest.callCoordinator")}
            </a>
          </div>
        </div>

        {/* Private recipient-only inbox */}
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
                    rev {item.revision} · {formatIst(item.createdAt)} IST
                  </div>
                </li>
              ))}
            </ul>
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
