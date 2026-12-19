import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrivalHealth,
  DriverPage,
  GuestPage,
  createHttpPeopleClient,
  defaultMockPeopleClient,
  type MockScenario,
} from "../../../web/src/people/index";

const KNOWN_SCENARIOS = new Set<string>([
  "normal",
  "driver_arrived",
  "offline",
  "offline_then_reconcile",
  "stale_409",
  "expired_401",
  "forbidden_403",
  "manual_override",
  "race_driver_first",
  "race_planner_first",
  "driver_issue_handoff",
  "pooled_partial_no_show",
  "guest_wrong_scope_403",
  "session_expired_401",
  "reassigned_suppress_old_inbox",
  "fault_auth_401",
  "fault_rate_limit_429",
  "fault_5xx_circuit_open",
  "fault_diversion_and_terminal_change",
]);

function applyHealthScenarioFromQuery(): void {
  const params = new URLSearchParams(window.location.search);
  const scenario = params.get("scenario");
  if (scenario && KNOWN_SCENARIOS.has(scenario)) {
    defaultMockPeopleClient.setScenario(scenario as MockScenario);
  }
}

function CoordinatorMiniPane() {
  const [snapshot, setSnapshot] = useState(() =>
    defaultMockPeopleClient.getCoordinatorSnapshot()
  );
  const [lastActionMsg, setLastActionMsg] = useState<string>("");

  const refresh = useCallback(() => {
    setSnapshot(defaultMockPeopleClient.getCoordinatorSnapshot());
  }, []);

  useEffect(() => {
    const id = window.setInterval(refresh, 1000);
    const onStorage = () => refresh();
    window.addEventListener("storage", onStorage);
    let channel: BroadcastChannel | null = null;
    if ("BroadcastChannel" in window) {
      channel = new BroadcastChannel("baraat_dispatch_mock_sync");
      channel.onmessage = () => refresh();
    }
    return () => {
      window.clearInterval(id);
      window.removeEventListener("storage", onStorage);
      channel?.close();
    };
  }, [refresh]);

  const anyAckPending = snapshot.runs.some((r) => r.coordinatorAckRequired);

  return (
    <main
      style={{
        maxWidth: "58rem",
        margin: "0 auto",
        padding: "1rem",
        display: "grid",
        gap: "1rem",
      }}
    >
      <header
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "0.75rem",
          background: "#FFFFFF",
          padding: "0.9rem 1.1rem",
          borderRadius: "12px",
          border: "1px solid #D8D4CA",
        }}
      >
        <div>
          <span
            style={{
              fontSize: "0.72rem",
              fontWeight: 700,
              textTransform: "uppercase",
              letterSpacing: "0.06em",
              color: "#D89532",
            }}
          >
            Local Coordinator Harness · Wedding #{snapshot.weddingId}
          </span>
          <h1 style={{ margin: "0.15rem 0 0", fontSize: "1.25rem" }}>
            BaraatDispatch Operations Board (SIMULATED)
          </h1>
        </div>
        <div style={{ display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
          <span
            data-testid="coord-revision"
            style={{
              background: "#14283F",
              color: "#FFFFFF",
              padding: "0.3rem 0.65rem",
              borderRadius: "999px",
              fontWeight: 700,
              fontSize: "0.85rem",
            }}
          >
            rev {snapshot.revision}
          </span>
          <nav style={{ display: "flex", gap: "0.5rem", fontSize: "0.85rem" }}>
            <a href="/driver">Driver</a>
            <a href="/guest">Guest</a>
            <a href="/health">Health</a>
          </nav>
        </div>
      </header>

      <section
        aria-label="Coordinator Actions"
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "0.6rem",
          background: "#FFFFFF",
          padding: "0.85rem 1rem",
          borderRadius: "12px",
          border: "1px solid #D8D4CA",
        }}
      >
        <button
          type="button"
          data-testid="coord-apply-delay"
          onClick={() => {
            const res = defaultMockPeopleClient.simulateDelayProposal(45);
            setLastActionMsg(
              `Applied +${res.delayAppliedMin}m fog delay repair -> rev ${res.revision}`
            );
            refresh();
          }}
          style={{
            minHeight: "44px",
            background: "#D89532",
            color: "#14283F",
            border: "none",
            borderRadius: "8px",
            padding: "0.55rem 0.9rem",
            fontWeight: 700,
            cursor: "pointer",
          }}
        >
          Apply +45m Fog Delay & Reassign
        </button>

        <button
          type="button"
          data-testid="coord-ack-handoff"
          disabled={!anyAckPending}
          onClick={() => {
            defaultMockPeopleClient.simulateCoordinatorAckAndHandoff(
              "R1",
              "R2",
              "Cab 02",
              "Coordinator acknowledged issue & reassigned safely."
            );
            setLastActionMsg("Coordinator acknowledged active issue & handoff.");
            refresh();
          }}
          style={{
            minHeight: "44px",
            background: anyAckPending ? "#17866B" : "#9AA5B1",
            color: "#FFFFFF",
            border: "none",
            borderRadius: "8px",
            padding: "0.55rem 0.9rem",
            fontWeight: 700,
            cursor: anyAckPending ? "pointer" : "not-allowed",
          }}
        >
          Acknowledge & Record Handoff
        </button>

        <button
          type="button"
          data-testid="coord-reset"
          onClick={() => {
            defaultMockPeopleClient.resetMockState();
            setLastActionMsg("Reset G1 local mock state.");
            refresh();
          }}
          style={{
            minHeight: "44px",
            background: "#FFFFFF",
            color: "#14283F",
            border: "1px solid #14283F",
            borderRadius: "8px",
            padding: "0.55rem 0.9rem",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          Reset G1 State
        </button>

        {lastActionMsg && (
          <span style={{ alignSelf: "center", fontSize: "0.85rem", color: "#17866B", fontWeight: 600 }}>
            {lastActionMsg}
          </span>
        )}
      </section>

      <section
        aria-label="Live Runs"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(16rem, 1fr))",
          gap: "0.75rem",
        }}
      >
        {snapshot.runs.map((run) => (
          <div
            key={run.runId}
            data-testid={`coord-run-${run.runId}`}
            style={{
              background: "#FFFFFF",
              border: "1px solid #D8D4CA",
              borderRadius: "10px",
              padding: "0.8rem",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700 }}>
              <span>
                {run.runId} · {run.cabId}
              </span>
              <span>{run.state}</span>
            </div>
            <div style={{ fontSize: "0.82rem", color: "#52606D", marginTop: "0.25rem" }}>
              {run.origin} · groups: {run.groupIds.join(", ")} · ver {run.version}
            </div>
          </div>
        ))}
      </section>

      <section aria-label="Guest Readiness">
        <ul style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: "0.4rem" }}>
          {snapshot.groups.map((grp) => (
            <li
              key={grp.groupId}
              data-testid={`coord-group-${grp.groupId}`}
              style={{
                background: "#FFFFFF",
                border: "1px solid #E2DED5",
                borderRadius: "8px",
                padding: "0.55rem 0.75rem",
                fontSize: "0.85rem",
                display: "flex",
                justifyContent: "space-between",
                flexWrap: "wrap",
                gap: "0.4rem",
              }}
            >
              <strong>
                {grp.groupId} · {grp.familyName} ({grp.assignedRunId})
              </strong>
              <span>
                {grp.meetingPoint} · {grp.readinessState}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <ArrivalHealth />
    </main>
  );
}

const LIVE_PROBE_HTTP_CLIENT = createHttpPeopleClient("http://127.0.0.1:4173/mock-remote");

function HarnessApp() {
  const path = window.location.pathname;
  if (path.startsWith("/live-client-driver")) {
    return <DriverPage transport={LIVE_PROBE_HTTP_CLIENT} />;
  }
  if (path.startsWith("/driver")) {
    return <DriverPage />;
  }
  if (path.startsWith("/guest")) {
    return <GuestPage />;
  }
  if (path.startsWith("/health")) {
    applyHealthScenarioFromQuery();
    return (
      <main style={{ maxWidth: "48rem", margin: "0 auto", padding: "1rem" }}>
        <ArrivalHealth />
      </main>
    );
  }
  return <CoordinatorMiniPane />;
}

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <HarnessApp />
    </StrictMode>
  );
}
