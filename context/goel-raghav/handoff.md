# Handoff — goel-raghav (`Raghav-Code-dt`)

## C7 Runbook, Schedule Stability & Clean Reset Verification (2026-12-18 20:42 IST)

- **Branch / Base SHA:** `dev/goel-raghav` (base `8d28a21`)
- **Region / Stack:** `ap-southeast-2` / `baraat-dispatch-staging` (`UPDATE_COMPLETE`)
- **Amplify Preview:** `https://staging.d3fh0i41stzxlu.amplifyapp.com` (`200 OK`)
- **API Base URL:** `https://388ib06ez5.execute-api.ap-southeast-2.amazonaws.com/staging`
- **Completed:**
  - `PollerScheduleState` defaults to `DISABLED` so scheduled polling does not mutate `WED#101` mid-demo; toggleable via `sam deploy --parameter-overrides PollerScheduleState=ENABLED`.
  - Full deployment, secret-injection, reset, rollback, and cleanup guide published in `docs/cloud/deployment-runbook.md`.
  - Clean `WED#101` reset exercised (`revision: 1`), `9/9` unit tests passed, `/v1/health` and Amplify Hosting both return `200 OK`.
