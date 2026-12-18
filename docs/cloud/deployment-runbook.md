# BaraatDispatch — AWS Deployment, Reset & Rollback Runbook

- **Owner:** `goel-raghav` (`Raghav-Code-dt`)
- **Region:** `ap-southeast-2` (Sydney)
- **SAM Stack:** `baraat-dispatch-staging`
- **Amplify App:** `baraat-dispatch-staging` (`https://staging.d3fh0i41stzxlu.amplifyapp.com`)
- **API Base URL:** `https://388ib06ez5.execute-api.ap-southeast-2.amazonaws.com/staging`

---

## 1. Prerequisites

- AWS CLI v2 authenticated (`aws login` + `aws sts get-caller-identity --region ap-southeast-2`)
- AWS SAM CLI + Docker Desktop running
- Python 3.14+ venv (`aws/.venv` with `boto3` and `botocore[crt]`)
- Node.js 24+ (for `web/` Vite build)

---

## 2. Build & Deploy Backend (SAM)

```powershell
# 1. Sync pure-Python packages/dispatch & packages/operations into Lambda layer
.\aws\.venv\Scripts\python.exe aws\scripts\sync_packages.py

# 2. Validate, build in Amazon Linux Python 3.12 container, and deploy
cd aws
sam validate --region ap-southeast-2
sam build --use-container
sam deploy --no-confirm-changeset --no-fail-on-empty-changeset
```

To enable scheduled 15-minute background polling with live provider keys:
```powershell
sam deploy --parameter-overrides "StageName=staging AllowedOrigin=http://localhost:5173 PollerScheduleState=ENABLED"
```

---

## 3. Inject Live Provider Secrets (No Commits)

```powershell
aws ssm put-parameter --region ap-southeast-2 --name "/baraat-dispatch/staging/train-api-key" --type SecureString --value "<TRAIN_KEY>" --overwrite
aws ssm put-parameter --region ap-southeast-2 --name "/baraat-dispatch/staging/flight-api-key" --type SecureString --value "<FLIGHT_KEY>" --overwrite
```

---

## 4. Deploy Frontend Preview (AWS Amplify Hosting)

```powershell
cd web
$env:VITE_API_BASE_URL="https://388ib06ez5.execute-api.ap-southeast-2.amazonaws.com/staging"
$env:VITE_COGNITO_USER_POOL_ID="ap-southeast-2_UarBUWZID"
$env:VITE_COGNITO_CLIENT_ID="1abo1jeakqmd2qjbbor58tlv76"
$env:VITE_AWS_REGION="ap-southeast-2"
npm ci
npm run build
Compress-Archive -Path dist\* -DestinationPath ..\aws\web-dist.zip -Force
cd ..
.\aws\.venv\Scripts\python.exe aws\scripts\deploy_amplify.py
Remove-Item aws\web-dist.zip -ErrorAction SilentlyContinue
```

---

## 5. Clean Demo Reset (`WED#101` / Golden Fixture G1)

```powershell
# Purges stale WED#101 items (EVENT#, OUTBOX#, INBOX#, DECISION#) and re-seeds revision 1
.\aws\.venv\Scripts\python.exe aws\scripts\seed_demo.py --region ap-southeast-2 --stage staging --table baraat-dispatch-staging
```

---

## 6. Verification & Alarms

```powershell
# Unit tests
.\aws\.venv\Scripts\python.exe -m unittest discover -s aws/tests -v

# Live T11-T15 + 100-trial contention suite
.\aws\.venv\Scripts\python.exe aws\scripts\run_c6_suite.py --trials 100

# Alarm & DLQ check
aws cloudwatch describe-alarms --alarm-name-prefix baraat-dispatch --region ap-southeast-2 --output table
```

---

## 7. Rollback & Post-Event Cleanup

- **Code/Infra Rollback:** Check out previous known-good commit on `dev/goel-raghav`, re-run `sync_packages.py`, `sam build --use-container`, and `sam deploy`.
- **Full Teardown (Post-Judging):**
  ```powershell
  aws cloudformation delete-stack --stack-name baraat-dispatch-staging --region ap-southeast-2
  aws amplify delete-app --app-id <AMPLIFY_APP_ID> --region ap-southeast-2
  ```
