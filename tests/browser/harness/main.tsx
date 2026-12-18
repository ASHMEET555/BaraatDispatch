import React, { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrivalHealth,
  DriverPage,
  GuestPage,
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
]);

function applyHealthScenarioFromQuery(): void {
  const params = new URLSearchParams(window.location.search);
  const scenario = params.get("scenario");
  if (scenario && KNOWN_SCENARIOS.has(scenario)) {
    defaultMockPeopleClient.setScenario(scenario as MockScenario);
  }
}

function HarnessApp() {
  const path = window.location.pathname;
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
  return (
    <main style={{ maxWidth: "36rem", margin: "2rem auto", padding: "1rem" }}>
      <h1>BaraatDispatch People Test Harness</h1>
      <ul>
        <li>
          <a href="/driver">Driver</a>
        </li>
        <li>
          <a href="/guest">Guest</a>
        </li>
        <li>
          <a href="/health">Arrival Health</a>
        </li>
      </ul>
    </main>
  );
}

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <HarnessApp />
    </StrictMode>
  );
}
