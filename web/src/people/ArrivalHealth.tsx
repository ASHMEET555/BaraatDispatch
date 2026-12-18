import { useCallback, useEffect, useState } from "react";
import { useVisibilityAwarePolling, type PeopleTransport } from "./client";
import { t } from "./i18n";
import { defaultMockPeopleClient } from "./mockApi";
import type { ArrivalHealthItem, Locale } from "./types";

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

function reliabilityColor(rel: ArrivalHealthItem["reliability"]): string {
  switch (rel) {
    case "HIGH":
      return PALETTE.emerald;
    case "MEDIUM":
      return PALETTE.saffron;
    case "LOW":
    case "STALE":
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

  const load = useCallback(async () => {
    if (!transport.getArrivalHealth) return;
    try {
      const next = await transport.getArrivalHealth();
      setItems(next);
    } catch {
      // Keep last known independent feed cards visible
    }
  }, [transport]);

  useEffect(() => {
    void load();
  }, [load]);

  useVisibilityAwarePolling(load, Boolean(transport.getArrivalHealth), 5000, 20000);

  return (
    <section
      aria-label={t(initialLocale, "arrivalHealth.title")}
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(15rem, 1fr))",
        gap: "0.75rem",
        margin: "0.75rem 0",
      }}
    >
      {items.map((item) => (
        <div
          key={item.arrivalId}
          style={{
            background: "#FFFFFF",
            color: PALETTE.navy,
            border: `1px solid ${item.healthy ? "#D8D4CA" : PALETTE.red}`,
            borderRadius: "10px",
            padding: "0.75rem",
            fontSize: "0.85rem",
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
            <div style={{ display: "flex", gap: "0.3rem", alignItems: "center" }}>
              {item.isMock && (
                <span
                  style={{
                    background: "#EFE7D6",
                    color: PALETTE.navy,
                    fontSize: "0.68rem",
                    fontWeight: 700,
                    padding: "0.15rem 0.4rem",
                    borderRadius: "999px",
                  }}
                >
                  {t(initialLocale, "arrivalHealth.simulated")}
                </span>
              )}
              <span
                style={{
                  background: reliabilityColor(item.reliability),
                  color: "#FFFFFF",
                  fontSize: "0.68rem",
                  fontWeight: 700,
                  padding: "0.15rem 0.45rem",
                  borderRadius: "999px",
                }}
              >
                {item.reliability}
              </span>
            </div>
          </div>

          <div style={{ fontWeight: 600, marginBottom: "0.2rem" }}>{item.serviceNumber}</div>
          <div style={{ color: "#52606D", fontSize: "0.78rem", marginBottom: "0.3rem" }}>
            {item.source} · {t(initialLocale, "arrivalHealth.age")}:{" "}
            {item.ageMinutes !== null ? `${item.ageMinutes}m` : "unknown"}
          </div>

          {item.healthy ? (
            <div style={{ fontSize: "0.8rem" }}>
              {t(initialLocale, "arrivalHealth.heuristic")}:{" "}
              <strong>
                {formatIst(item.earliestIso)}–{formatIst(item.latestIso)} IST
              </strong>
            </div>
          ) : (
            <div style={{ color: PALETTE.red, fontSize: "0.8rem", fontWeight: 600 }}>
              {item.errorMessage ?? t(initialLocale, "arrivalHealth.outage")}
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
              {item.manualOverride.reason} ({t(initialLocale, "arrivalHealth.expires")}{" "}
              {formatIst(item.manualOverride.expiresAt)} IST)
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
