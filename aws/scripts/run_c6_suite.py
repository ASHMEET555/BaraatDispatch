"""C6 Cloud Contention (100+ trials) and T11-T15 Integration Verification Harness."""

import argparse
import concurrent.futures
import json
import random
import statistics
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import boto3
from seed_demo import seed_wedding_101


def _http(method: str, url: str, headers: dict[str, str] | None = None, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any], float]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return resp.status, json.loads(resp.read().decode("utf-8")), elapsed_ms
    except urllib.error.HTTPError as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        raw = exc.read().decode("utf-8", errors="ignore")
        try:
            parsed = json.loads(raw) if raw else {}
        except Exception:
            parsed = {"raw": raw}
        return exc.code, parsed, elapsed_ms


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="https://388ib06ez5.execute-api.ap-southeast-2.amazonaws.com/staging")
    parser.add_argument("--region", default="ap-southeast-2")
    parser.add_argument("--table", default="baraat-dispatch-staging")
    parser.add_argument("--user-pool-id", default="ap-southeast-2_UarBUWZID")
    parser.add_argument("--client-id", default="1abo1jeakqmd2qjbbor58tlv76")
    parser.add_argument("--trials", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20261219)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    cog = boto3.client("cognito-idp", region_name=args.region)
    ddb = boto3.resource("dynamodb", region_name=args.region)
    table = ddb.Table(args.table)
    fixture_path = Path(__file__).resolve().parents[2] / "contracts" / "v1" / "wedding-101.json"
    arrival_evt = json.loads((Path(__file__).resolve().parents[2] / "contracts" / "v1" / "arrival-updated.json").read_text(encoding="utf-8"))

    test_user = "c6-suite-coord@example.com"
    test_pw = "TempCoord#2026!"
    try:
        cog.admin_create_user(
            UserPoolId=args.user_pool_id,
            Username=test_user,
            UserAttributes=[{"Name": "email", "Value": test_user}, {"Name": "email_verified", "Value": "true"}],
            MessageAction="SUPPRESS",
        )
    except cog.exceptions.UsernameExistsException:
        pass
    cog.admin_set_user_password(UserPoolId=args.user_pool_id, Username=test_user, Password=test_pw, Permanent=True)
    jwt = cog.initiate_auth(
        ClientId=args.client_id,
        AuthFlow="USER_PASSWORD_AUTH",
        AuthParameters={"USERNAME": test_user, "PASSWORD": test_pw},
    )["AuthenticationResult"]["IdToken"]

    coord_hdr = {"Authorization": f"Bearer {jwt}"}
    results: dict[str, Any] = {"sha": sha, "seed": args.seed, "region": args.region, "tests": {}}

    try:
        # T11: Driver D2 (Cab 02) locks -> delay moves Mehta (G2) to Cab 03 (R3)
        seed_wedding_101(table, fixture_path)
        _, d2_ex, _ = _http("POST", f"{args.base_url}/v1/sessions/exchange", body={"token": "demo-invite-driver-d2"})
        # Seed D2 invite temporarily for T11
        import hashlib
        d2_hash = hashlib.sha256(b"demo-invite-driver-d2").hexdigest()
        table.put_item(Item={"PK": f"INVITE#{d2_hash}", "SK": "META", "weddingId": "101", "role": "driver", "actorId": "D2", "revoked": False, "ttl": int(time.time()) + 3600})
        _, d2_ex, _ = _http("POST", f"{args.base_url}/v1/sessions/exchange", body={"token": "demo-invite-driver-d2"})
        d2_hdr = {"Authorization": f"Bearer {d2_ex['sessionToken']}"}
        s1, _, _ = _http("POST", f"{args.base_url}/v1/me/runs/R2/actions", headers=d2_hdr, body={"action": "CONFIRMED", "expectedRevision": 1, "runVersion": 1})
        s2, _, _ = _http("POST", f"{args.base_url}/v1/me/runs/R2/actions", headers=d2_hdr, body={"action": "EN_ROUTE", "expectedRevision": 2, "runVersion": 2})
        s3, t11_res, _ = _http("POST", f"{args.base_url}/v1/weddings/101/events", headers={**coord_hdr, "Idempotency-Key": "t11-evt"}, body=arrival_evt)
        r3_groups = next((r["groupIds"] for r in t11_res.get("changedRuns", []) if r["runId"] == "R3"), [])
        results["tests"]["T11"] = (s1 == 200 and s2 == 200 and s3 == 200 and "G2" in r3_groups)

        # T12: Planner commits first (rev 2), stale driver D1 (expRev 1) gets 409
        seed_wedding_101(table, fixture_path)
        _, d1_ex, _ = _http("POST", f"{args.base_url}/v1/sessions/exchange", body={"token": "demo-invite-driver-d1"})
        d1_hdr = {"Authorization": f"Bearer {d1_ex['sessionToken']}"}
        p_st, _, _ = _http("POST", f"{args.base_url}/v1/weddings/101/events", headers={**coord_hdr, "Idempotency-Key": "t12-evt"}, body=arrival_evt)
        d_st, d_body, _ = _http("POST", f"{args.base_url}/v1/me/runs/R1/actions", headers=d1_hdr, body={"action": "CONFIRMED", "expectedRevision": 1, "runVersion": 1})
        results["tests"]["T12"] = (p_st == 200 and d_st == 409 and d_body.get("currentRevision") == 2)

        # T13: Duplicate idempotency key returns 200 same rev; reused key with different body returns 409
        d_dup, dup_body, _ = _http("POST", f"{args.base_url}/v1/weddings/101/events", headers={**coord_hdr, "Idempotency-Key": "t12-evt"}, body=arrival_evt)
        d_mis, _, _ = _http("POST", f"{args.base_url}/v1/weddings/101/events", headers={**coord_hdr, "Idempotency-Key": "t12-evt"}, body={**arrival_evt, "eventId": "different-evt"})
        results["tests"]["T13"] = (d_dup == 200 and dup_body.get("resultingRevision") == 2 and d_mis == 409)

        # T14: Unauthorized, invalid token, and non-demo simulation rejection
        u_st, _, _ = _http("GET", f"{args.base_url}/v1/weddings/101/board")
        bad_st, _, _ = _http("GET", f"{args.base_url}/v1/me/pickup", headers={"Authorization": "Bearer invalid.sig"})
        nd_st, _, _ = _http("POST", f"{args.base_url}/v1/weddings/999/simulations", headers=coord_hdr, body={"action": "pause_planner"})
        results["tests"]["T14"] = (u_st == 401 and bad_st == 401 and nd_st == 403)

        # T15: Reset increments sessionGeneration
        r_st, r_body, _ = _http("POST", f"{args.base_url}/v1/weddings/101/simulations", headers=coord_hdr, body={"action": "reset"})
        results["tests"]["T15"] = (r_st == 200 and int(r_body.get("sessionGeneration", 0)) >= 2)

        # 100+ Contention Trials (racing driver action vs coordinator event on same revision)
        seed_wedding_101(table, fixture_path)
        _, d1_ex, _ = _http("POST", f"{args.base_url}/v1/sessions/exchange", body={"token": "demo-invite-driver-d1"})
        d1_hdr = {"Authorization": f"Bearer {d1_ex['sessionToken']}"}

        latencies_ms: list[float] = []
        passed_trials = 0
        conflict_count = 0
        both_orders = {"driver_200": 0, "event_200": 0, "driver_409": 0, "event_409": 0}

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            for i in range(args.trials):
                # Read current revision & R1 version
                _, board, _ = _http("GET", f"{args.base_url}/v1/weddings/101/board", headers=coord_hdr)
                rev = int(board["revision"])
                r1 = next(r for r in board["runs"] if r["runId"] == "R1")
                r1_ver = int(r1.get("version", 1))
                # Alternate state CONFIRMED / ASSIGNED or reset every 4 trials so R1 stays valid
                if r1.get("state") != "ASSIGNED":
                    seed_wedding_101(table, fixture_path)
                    _, d1_ex, _ = _http("POST", f"{args.base_url}/v1/sessions/exchange", body={"token": "demo-invite-driver-d1"})
                    d1_hdr = {"Authorization": f"Bearer {d1_ex['sessionToken']}"}
                    rev, r1_ver = 1, 1

                evt_i = {**arrival_evt, "eventId": f"c6-trial-{i}"}
                f_drv = pool.submit(_http, "POST", f"{args.base_url}/v1/me/runs/R1/actions", d1_hdr, {"action": "CONFIRMED", "expectedRevision": rev, "runVersion": r1_ver})
                f_evt = pool.submit(_http, "POST", f"{args.base_url}/v1/weddings/101/events", {**coord_hdr, "Idempotency-Key": f"c6-trial-{i}"}, evt_i)
                if rng.random() < 0.5:
                    st_d, _, ms_d = f_drv.result()
                    st_e, _, ms_e = f_evt.result()
                else:
                    st_e, _, ms_e = f_evt.result()
                    st_d, _, ms_d = f_drv.result()

                latencies_ms.extend([ms_d, ms_e])
                if st_d == 200:
                    both_orders["driver_200"] += 1
                elif st_d == 409:
                    both_orders["driver_409"] += 1
                    conflict_count += 1
                if st_e == 200:
                    both_orders["event_200"] += 1
                elif st_e == 409:
                    both_orders["event_409"] += 1
                    conflict_count += 1

                if st_d in (200, 409) and st_e in (200, 409) and (st_d == 200 or st_e == 200):
                    passed_trials += 1

        cold = latencies_ms[:10]
        warm = latencies_ms[10:]
        results["contention"] = {
            "trials": args.trials,
            "passed": passed_trials,
            "conflicts": conflict_count,
            "outcomes": both_orders,
            "cold_p50_ms": _percentile(cold, 50),
            "cold_p95_ms": _percentile(cold, 95),
            "warm_p50_ms": _percentile(warm, 50),
            "warm_p95_ms": _percentile(warm, 95),
            "mean_ms": round(statistics.mean(latencies_ms), 2),
        }
        print(json.dumps(results, indent=2))
        out_path = Path(__file__).resolve().parents[2] / "context" / "goel-raghav" / "evidence" / "c6-results.json"
        out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    finally:
        cog.admin_delete_user(UserPoolId=args.user_pool_id, Username=test_user)
        seed_wedding_101(table, fixture_path)


if __name__ == "__main__":
    main()
