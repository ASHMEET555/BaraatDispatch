# R6 Browser Evidence & T06–T10 / T16 Checklist

> **Honest Boundary Note:** All browser checks below run cleanly against the standalone local Vite harness (`tests/browser/harness/main.tsx`) backed by `MockPeopleApi`. As of `2026-12-18 21:10 IST`, `origin/main` (`web/src/main.tsx`) still mounts `demoSlots` and an integrated Amplify staging URL is not yet deployed; therefore **T16** is marked **`PASS (local harness)` / `PENDING_STAGING_DEPLOY`** until run against a live `BASE_URL`.

---

## 1. Test Commands

### Local Harness (self-contained Vite on `http://127.0.0.1:4173`)
```powershell
npm --prefix tests/browser run typecheck
npm --prefix tests/browser test
```

### Integrated Staging Verification (once `shell.tsx` & Amplify preview are deployed)
```powershell
$env:BASE_URL = "https://<staging-amplify-or-preview-url>"
# Optional scoped tokens for remote staging contexts:
# $env:COORDINATOR_TOKEN = "..."
# $env:DRIVER_TOKEN = "..."
# $env:GUEST_TOKEN = "..."
npm --prefix tests/browser test
```

---

## 2. Verification Matrix (`T06`–`T10`, `T16`)

| Test ID | Scope / Scenario | Spec File | Status |
| --- | --- | --- | --- |
| **T06** | Independent RailRadar (`12301`) & Aviationstack (`AI-801`) health cards, offline rate-limit isolation, manual override expiry without `Invalid Date`, `SIMULATED / MOCK` pills | `r5-source-health.spec.ts`, `r6-provider-faults.spec.ts` | **PASS (local harness)** |
| **T08** | Provider fault matrix: `fault_auth_401`, `fault_rate_limit_429` (`Retry-After: 120s`, `Quota left: 0`), `fault_5xx_circuit_open`, `fault_diversion_and_terminal_change` (feed conflict + manual override, zero phantom `ARRIVED`) | `r6-provider-faults.spec.ts` | **PASS (local harness)** |
| **T09** | Driver lifecycle, pooled boarding/`MARK_NO_SHOW` gates, active `REPORT_ISSUE` coordinator ack & handoff lock, `WRONG_GATE` revoking guest approach banner, rapid double-tap protection, `409` diff review, `offline_then_reconcile` | `r5-simultaneous-actions.spec.ts`, `r5-driver-issue-and-pooled.spec.ts`, `r6-driver-edge-cases.spec.ts` | **PASS (local harness)** |
| **T10** | Guest URL token scrubbing, `403`/`401` recovery with zero cross-family leakage, reassignment inbox suppression + cursor pagination, `360x640` & `390x844` zero overflow, `>= 44px` touch targets, keyboard nav (`Tab`/`Shift+Tab`/`Enter`), `role="alert"`/`role="status"`, EN/HI toggle with zero hardcoded English labels | `r5-guest-isolation-and-a11y.spec.ts`, `r6-mobile-a11y.spec.ts` | **PASS (local harness)** |
| **T16** | Three simultaneous sessions (Coordinator `/` + Driver `/driver` + Guest `/guest`) converging on committed revision `rev 4` after +45m fog delay & reassignment, zero duplicate inbox updates | `t16-three-session-sync.spec.ts` | **PASS (local harness) · `PENDING_STAGING_DEPLOY`** |

---

## 3. Demo Video Capture (`plan.md` Section 10 Segments)

Capture headless `.webm` footage into gitignored `tests/browser/artifacts/demo-clips/`:

```powershell
npm --prefix tests/browser run capture:demo
```

Generated segments:
- `tests/browser/artifacts/demo-clips/01-guest-ready-and-fog-delay.webm` — Sharma priority readiness + Coordinator +45m fog delay & repaired G1 roster with `ArrivalHealth` (`1280x800`).
- `tests/browser/artifacts/demo-clips/02-warm-wait-before-after-arrival.webm` — Mobile Warm Wait (`390x844`) indoor wait → driver `ARRIVED` unlocking `"Proceed to pickup point"` → EN/HI toggle.
- `tests/browser/artifacts/demo-clips/03-final-pickup-completed.webm` — Pooled family boarding completion and `"Journey completed"` with `MOCK / SIMULATED` pill visible (`390x844`).

> **Note:** `tests/browser/.gitignore` ignores `node_modules/`, `test-results/`, `playwright-report/`, `artifacts/`, and `*.webm`/`*.mp4` so binary clips stay untracked.
