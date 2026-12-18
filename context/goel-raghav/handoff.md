# Handoff — goel-raghav (`Raghav-Code-dt`)

## C1 Staging Baseline (2026-12-18 19:00 IST)

- **Branch / Base SHA:** `dev/goel-raghav` (`6393912`, uncommitted C1 changes ready for commit)
- **Region:** `ap-southeast-2` (Sydney)
- **Stack:** `baraat-dispatch-staging` (`CREATE_COMPLETE`)
- **Non-secret Stack Outputs:**
  - `ApiBaseUrl`: `https://388ib06ez5.execute-api.ap-southeast-2.amazonaws.com/staging`
  - `DispatchTableName`: `baraat-dispatch-staging` (`ACTIVE`, `PAY_PER_REQUEST`, Streams `NEW_AND_OLD_IMAGES`, TTL `ttl`)
  - `CognitoUserPoolId`: `ap-southeast-2_UarBUWZID`
  - `CognitoClientId`: `1abo1jeakqmd2qjbbor58tlv76`
- **Smoke Test:**
  - `GET https://388ib06ez5.execute-api.ap-southeast-2.amazonaws.com/staging/v1/health` → `200 OK`, `{"status":"ok","stub":true,"tableStatus":"ACTIVE"}`
- **Notes for Teammates:**
  - `ASHMEET555`: Please review `c-type` → `goel-raghav` rename in `.github/CODEOWNERS` and `AGENTS.md` when merging PR. `web/src/cloud/` will consume the Cognito & API outputs above once `C2`/`A1` align.
  - `IrrelevantGuy69`: No secrets provisioned yet; share provider keys privately when ready for `C2`/`C4` Secrets Manager injection.
