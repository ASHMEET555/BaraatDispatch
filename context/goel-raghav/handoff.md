# Handoff — goel-raghav (`Raghav-Code-dt`)

## C4 Package Integration, Scheduled Ingestion, EventBridge & Amplify Preview (2026-12-18 19:50 IST)

- **Branch / Base SHA:** `dev/goel-raghav` (base `fa77afa`)
- **Region / Stack:** `ap-southeast-2` / `baraat-dispatch-staging` (`UPDATE_COMPLETE`)
- **Amplify Hosting Preview:** `https://staging.d3fh0i41stzxlu.amplifyapp.com` (`SUCCEED`, `200 OK`)
- **Non-secret Stack Outputs:**
  - `ApiBaseUrl`: `https://388ib06ez5.execute-api.ap-southeast-2.amazonaws.com/staging`
  - `DispatchTableName`: `baraat-dispatch-staging` (`WED#101` seeded at `revision: 1`)
  - `CognitoUserPoolId`: `ap-southeast-2_UarBUWZID`
  - `CognitoClientId`: `1abo1jeakqmd2qjbbor58tlv76`
- **Verified End-to-End Ingestion:**
  - `PollerFunction` (`baraat-dispatch-poller-staging`) → EventBridge (`baraat.dispatch.ingestion` / `ARRIVAL_UPDATED`) → `PlannerFunction` (`baraat-dispatch-planner-staging`) → DynamoDB atomic commit (`revision: 3`, `PLAN-3`), re-seeded to `revision: 1`.
- **Notes for Teammates:**
  - `web/src/cloud/index.ts` exports `cloudConfig`, `isCloudConfigured`, `createCloudTransport`, and `exchangeInviteToken` matching `web/src/shell.tsx`.
  - Note: Amplify CORS origin (`AllowedOrigin` parameter in `aws/samconfig.toml`) can be updated to `https://staging.d3fh0i41stzxlu.amplifyapp.com` when wiring live browser calls.
