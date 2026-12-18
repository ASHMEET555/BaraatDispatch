# Handoff — goel-raghav (`Raghav-Code-dt`)

## C2 API Gateway, Auth, Secrets & Demo Tenant (2026-12-18 19:15 IST)

- **Branch / Base SHA:** `dev/goel-raghav` (merged `origin/main` `bce369c`)
- **Region / Stack:** `ap-southeast-2` / `baraat-dispatch-staging` (`UPDATE_COMPLETE`)
- **Non-secret Stack Outputs:**
  - `ApiBaseUrl`: `https://388ib06ez5.execute-api.ap-southeast-2.amazonaws.com/staging`
  - `DispatchTableName`: `baraat-dispatch-staging` (seeded with `WED#101` from `contracts/v1/wedding-101.json`)
  - `CognitoUserPoolId`: `ap-southeast-2_UarBUWZID`
  - `CognitoClientId`: `1abo1jeakqmd2qjbbor58tlv76`
- **Verified Live Endpoints:**
  - `GET /v1/health` → `200 OK` (`tableStatus: ACTIVE`)
  - `GET /v1/weddings/101/board` (no auth) → `401 Unauthorized`
  - `GET /v1/weddings/101/board` (Cognito JWT) → `200 OK` (`revision: 1`, 4 groups, 3 cabs, 3 runs)
  - `POST /v1/sessions/exchange` (`demo-invite-guest-g2`) + `GET /v1/me/pickup` → `200 OK` (`Mehta`, `R1`)
- **SSM Parameter Store Paths (no secrets in repo):**
  - `/baraat-dispatch/staging/session-signing-secret`
  - `/baraat-dispatch/staging/train-api-key` (placeholder)
  - `/baraat-dispatch/staging/flight-api-key` (placeholder)
