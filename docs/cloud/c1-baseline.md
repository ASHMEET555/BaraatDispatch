# C1 — AWS Baseline, Identity & Storage Design

- **Owner:** `goel-raghav` (`Raghav-Code-dt`)
- **Region:** `ap-southeast-2` (Sydney)
- **Account Limits Checked (2026-12-18):**
  - Lambda Concurrent Executions: `400`
  - Lambda Unzipped Code Size Limit: `250 MB` (`262144000` bytes)
  - Lambda Zipped Code Size Limit: `50 MB` (`52428800` bytes)

## Cost-Conserving Architecture Choices (Builders Account)

1. **API Gateway HTTP API (v2):** Used instead of REST API v1 (~70% lower cost, built-in Cognito JWT authorizer, native CORS, stage throttling at 25 req/s, burst 50).
2. **DynamoDB On-Demand (`PAY_PER_REQUEST`):** Single table `baraat-dispatch-<stage>` with `PK`/`SK` string keys, `NEW_AND_OLD_IMAGES` Streams enabled, and `ttl` attribute enabled for demo session/token cleanup. PITR disabled for hackathon cost control.
3. **No VPC / NAT Gateway:** Lambdas run outside a VPC, avoiding NAT Gateway hourly/data charges.
4. **CloudWatch Logs:** Explicit 7-day retention on Lambda log groups.
5. **Cognito User Pool:** Coordinator-only authentication (`ALLOW_USER_SRP_AUTH`, `ALLOW_USER_PASSWORD_AUTH`, `ALLOW_REFRESH_TOKEN_AUTH`); no paid Advanced Security or SMS/SNS MFA.
6. **Budget Alert:** Optional `$10/month` AWS Budgets alert at 80% actual spend via `BudgetAlertEmail` parameter.

## Single-Table Key Design (`WED#<id>`)

| `PK` | `SK` | Purpose |
| --- | --- | --- |
| `WED#101` | `META` | Wedding config, timezone, policy version |
| `WED#101` | `PLAN` | Authoritative schedule revision & active plan ID |
| `WED#101` | `GROUP#<id>` | Guest group |
| `WED#101` | `CAB#<id>` | Vehicle and availability |
| `WED#101` | `RUN#<id>` | Scheduled journey & commitment state |
| `WED#101` | `ARRIVAL#<id>` | Train or flight arrival state |
| `WED#101` | `EVENT#<id>` | Processed disruption event (idempotency) |
| `WED#101` | `REPAIR#<id>` | Pending/settled repair operation |
| `WED#101` | `DECISION#<id>` | Replanning explanation & audit record |
| `WED#101` | `OUTBOX#<id>` | Transactional notification record |
