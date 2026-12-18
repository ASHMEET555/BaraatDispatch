import { useCallback, useEffect, useRef, useState } from "react";
import { isAbortError, useVisibilityAwarePolling, type PeopleTransport } from "./client";
import { t } from "./i18n";
import { defaultMockPeopleClient } from "./mockApi";
import type { ArrivalHealthItem, Locale, SourceHealthState } from "./types";

export interface ArrivalHealthProps {
  transport?: PeopleTransport;
  initialLocale?: Locale;
}

const PALETTE = {
  ivory: "#F8F6F1",
  navy: "#14283F",
  saffron: "#D89532",
  emerald: "#17866B",
  amber: "#E4A11B",
  red: "#C94444",
};

function formatIst(iso: string | null): string | null {
  if (!iso) return null;
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) return null;
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
  }).format(parsed);
}

function stateBadgeColor(state: SourceHealthState): string {
  switch (state) {
    case "HEALTHY":
      return PALETTE.emerald;
    case "MOCK_ONLY":
      return PALETTE.navy;
    case "DEGRADED":
    case "RATE_LIMITED":
      return PALETTE.amber;
    default:
      return PALETTE.red;
  }
}

export function ArrivalHealth({
  transport = defaultMockPeopleClient,
  initialLocale = "en",
}: ArrivalHealthProps = {}) {
  const [items, setItems] = useState<ArrivalHealthItem[]>([]);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const load = useCallback(
    async (signal?: AbortSignal): Promise<boolean> => {
      if (!transport.getArrivalHealth) return true;
      try {
        const next = await transport.getArrivalHealth(undefined, { signal });
        if (!mountedRef.current) return true;
        setItems(next);
        return true;
      } catch (err) {
        if (isAbortError(err)) return true;
        return false;
      }
    },
    [transport]
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => {
      controller.abort();
    };
  }, [load]);

  useVisibilityAwarePolling(load, Boolean(transport.getArrivalHealth), 5000, 20000, 30000);

  return (
    <section
      aria-label={t(initialLocale, "arrivalHealth.title")}
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(min(15rem, 100%), 1fr))",
        gap: "0.75rem",
        margin: "0.5rem 0",
        minWidth: 0,
      }}
    >
      {items.map((item) => {
        const earliest = formatIst(item.earliestIso);
        const latest = formatIst(item.latestIso);
        const hasWindow = earliest !== null && latest !== null;
        const overrideExpiry = item.manualOverride ? formatIst(item.manualOverride.expiresAt) : null;

        return (
          <div
            key={item.arrivalId}
            style={{
              background: "#FFFFFF",
              color: PALETTE.navy,
              border: `1px solid ${item.healthy ? "#D8D4CA" : PALETTE.red}`,
              borderRadius: "10px",
              padding: "0.75rem",
              fontSize: "0.85rem",
              minWidth: 0,
              overflowWrap: "anywhere",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.4rem",
                marginBottom: "0.35rem",
              }}
            >
              <strong>
                {t(
                  initialLocale,
                  item.mode === "TRAIN" ? "arrivalHealth.train" : "arrivalHealth.flight"
                )}
              </strong>
              <div style={{ display: "flex", gap: "0.3rem", alignItems: "center", flexWrap: "wrap" }}>
                <span
                  style={{
                    background: item.isMock ? "#EFE7D6" : "#E8F5F0",
                    color: item.isMock ? PALETTE.navy : PALETTE.emerald,
                    fontSize: "0.68rem",
                    fontWeight: 700,
                    padding: "0.15rem 0.4rem",
                    borderRadius: "999px",
                  }}
                >
                  {t(initialLocale, item.isMock ? "arrivalHealth.simulated" : "arrivalHealth.live")}
                </span>
                <span
                  style={{
                    background: stateBadgeColor(item.state),
                    color: "#FFFFFF",
                    fontSize: "0.68rem",
                    fontWeight: 700,
                    padding: "0.15rem 0.45rem",
                    borderRadius: "999px",
                  }}
                >
                  {t(initialLocale, `arrivalHealth.state.${item.state}`)}
                </span>
              </div>
            </div>

            <div style={{ fontWeight: 600, marginBottom: "0.2rem" }}>
              {item.serviceNumber} · <span>{item.status}</span>
            </div>
            <div style={{ color: "#52606D", fontSize: "0.78rem", marginBottom: "0.3rem" }}>
              {t(initialLocale, "arrivalHealth.provider")}: {item.providerName} ·{" "}
              {t(initialLocale, "arrivalHealth.age")}:{" "}
              {item.ageMinutes !== null ? `${item.ageMinutes}m` : t(initialLocale, "common.unknown")}
              {item.quotaRemaining !== null && item.quotaRemaining !== undefined
                ? ` · ${t(initialLocale, "arrivalHealth.quotaRemaining")}: ${item.quotaRemaining}`
                : ""}
            </div>

            {item.healthy ? (
              <div style={{ fontSize: "0.8rem" }}>
                {t(initialLocale, "arrivalHealth.heuristic")}:{" "}
                <strong>
                  {hasWindow
                    ? `${earliest}–${latest} IST`
                    : t(initialLocale, "arrivalHealth.windowUnknown")}
                </strong>
              </div>
            ) : (
              <div style={{ color: PALETTE.red, fontSize: "0.8rem", fontWeight: 600 }}>
                {item.errorMessage ?? t(initialLocale, "arrivalHealth.outage")}
              </div>
            )}

            {item.retryAfterSec !== null && item.retryAfterSec !== undefined && (
              <div style={{ color: PALETTE.amber, fontSize: "0.76rem", marginTop: "0.25rem", fontWeight: 600 }}>
                {t(initialLocale, "arrivalHealth.retryAfter")}: {item.retryAfterSec}s
              </div>
            )}

            {item.feedConflict && (
              <div style={{ color: PALETTE.amber, fontSize: "0.76rem", marginTop: "0.25rem", fontWeight: 600 }}>
                {t(initialLocale, "arrivalHealth.feedConflict")}
              </div>
            )}

            {item.manualRecoveryRecommended && (
              <div style={{ color: PALETTE.red, fontSize: "0.76rem", marginTop: "0.25rem", fontWeight: 600 }}>
                {t(initialLocale, "arrivalHealth.manualRecommended")}
              </div>
            )}

            {item.manualOverride && (
              <div
                style={{
                  marginTop: "0.4rem",
                  background: "#FDF3D7",
                  borderLeft: `3px solid ${PALETTE.amber}`,
                  padding: "0.35rem 0.5rem",
                  borderRadius: "4px",
                  fontSize: "0.75rem",
                }}
              >
                <strong>{t(initialLocale, "arrivalHealth.override")}:</strong>{" "}
                {item.manualOverride.reason}
                {overrideExpiry
                  ? ` (${t(initialLocale, "arrivalHealth.expires")} ${overrideExpiry} IST)`
                  : ""}
              </div>
            )}
          </div>
        );
      })}
    </section>
  );
}
