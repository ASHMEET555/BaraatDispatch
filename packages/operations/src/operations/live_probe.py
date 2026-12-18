"""Independent live provider probe CLI (RailRadar & Aviationstack).

Usage:
  python -m operations.live_probe --mode both
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from typing import Any

from .http_client import UrllibHttpClient, redact_secrets
from .models import ArrivalQuery, Mode, SystemClock
from .providers import RetryPolicy, fetch_flight, fetch_train


IST = timezone(timedelta(hours=5, minutes=30))


def _load_dotenv_if_present(env_path: Path | None = None) -> dict[str, str]:
    """Read key=value pairs from a local .env file without mutating or printing secrets."""
    candidate = env_path or (Path.cwd() / ".env")
    loaded: dict[str, str] = {}
    if not candidate.is_file():
        return loaded
    for line in candidate.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key:
            loaded[key] = val
    return loaded


def _get_env(name: str, dotenv_vars: dict[str, str], default: str = "") -> str:
    return os.environ.get(name, "").strip() or dotenv_vars.get(name, "").strip() or default


def probe_train_live(
    dotenv_vars: dict[str, str] | None = None,
    *,
    inspect_keys: bool = False,
) -> dict[str, Any]:
    env_map = dotenv_vars if dotenv_vars is not None else _load_dotenv_if_present()
    api_key = _get_env("TRAIN_API_KEY", env_map)
    if not api_key or api_key.startswith("MOCK_"):
        return {
            "provider": "railradar",
            "mode": "TRAIN",
            "outcome": "SKIPPED_MISSING_ENV",
            "missing": ["TRAIN_API_KEY"],
        }

    base_url = _get_env("TRAIN_API_BASE_URL", env_map, "https://api.railradar.in")
    train_no = _get_env("TRAIN_PROBE_NUMBER", env_map, "12919")
    today_ist = datetime.now(IST).strftime("%Y-%m-%d")
    probe_date = _get_env("TRAIN_PROBE_DATE", env_map, today_ist)
    dest = _get_env("TRAIN_PROBE_DEST", env_map, "NDLS")

    query = ArrivalQuery(
        wedding_id="probe",
        arrival_id="PROBE-TRAIN",
        mode=Mode.TRAIN,
        service_number=train_no,
        service_date=probe_date,
        destination=dest,
    )
    client = UrllibHttpClient()
    res = fetch_train(
        query,
        client,
        base_url=base_url,
        api_key=api_key,
        retry_policy=RetryPolicy(max_attempts=1, timeout_s=5.0),
        clock=SystemClock(),
    )
    if res.ok and res.observation:
        obs = res.observation
        out: dict[str, Any] = {
            "provider": "railradar",
            "mode": "TRAIN",
            "outcome": "LIVE_SUCCESS",
            "topLevelKeys": list(res.top_level_keys),
            "rateLimitHeaders": res.rate_limit_headers,
            "observationSummary": {
                "serviceNumber": obs.service_number,
                "serviceDate": obs.service_date,
                "destination": obs.destination,
                "status": obs.status.value,
                "scheduledAt": obs.scheduled_at.isoformat() if obs.scheduled_at else None,
                "estimatedAt": obs.estimated_at.isoformat() if obs.estimated_at else None,
                "actualAt": obs.actual_at.isoformat() if obs.actual_at else None,
                "observedAt": obs.observed_at.isoformat() if obs.observed_at else None,
                "isMock": obs.is_mock,
            },
        }
        if inspect_keys:
            out["schemaKeys"] = res.schema_shape
        return out

    fault = res.fault
    return {
        "provider": "railradar",
        "mode": "TRAIN",
        "outcome": "LIVE_FAULT",
        "topLevelKeys": list(res.top_level_keys),
        "rateLimitHeaders": res.rate_limit_headers,
        "fault": {
            "kind": fault.kind.value if fault else "UNKNOWN",
            "statusCode": fault.status_code if fault else None,
            "message": redact_secrets(fault.message) if fault else "Unknown failure",
            "retryable": fault.retryable if fault else False,
            "retryAfterSeconds": fault.retry_after_seconds if fault else None,
        },
    }


def probe_flight_live(
    dotenv_vars: dict[str, str] | None = None,
    *,
    inspect_keys: bool = False,
    any_flight: bool = False,
    limit: int | None = None,
) -> dict[str, Any]:
    env_map = dotenv_vars if dotenv_vars is not None else _load_dotenv_if_present()
    api_key = _get_env("FLIGHT_API_KEY", env_map)
    if not api_key or api_key.startswith("MOCK_"):
        return {
            "provider": "aviationstack",
            "mode": "FLIGHT",
            "outcome": "SKIPPED_MISSING_ENV",
            "missing": ["FLIGHT_API_KEY"],
        }

    base_url = _get_env("FLIGHT_API_BASE_URL", env_map, "https://api.aviationstack.com/v1")
    flight_iata = "" if any_flight else _get_env("FLIGHT_PROBE_IATA", env_map, "")
    discovery = any_flight or not flight_iata
    effective_limit = limit if limit is not None else (1 if discovery else None)
    today_ist = datetime.now(IST).strftime("%Y-%m-%d")
    dest = _get_env("FLIGHT_PROBE_DEST", env_map, "DEL")

    query = ArrivalQuery(
        wedding_id="probe",
        arrival_id="PROBE-FLIGHT",
        mode=Mode.FLIGHT,
        service_number=flight_iata or "MATCH_FIRST",
        service_date=today_ist,
        destination=dest,
    )
    client = UrllibHttpClient()
    res = fetch_flight(
        query,
        client,
        base_url=base_url,
        api_key=api_key,
        free_tier_mode=True,
        limit=effective_limit,
        match_first=discovery,
        retry_policy=RetryPolicy(max_attempts=1, timeout_s=5.0),
        clock=SystemClock(),
    )
    if res.ok and res.observation:
        obs = res.observation
        out_f: dict[str, Any] = {
            "provider": "aviationstack",
            "mode": "FLIGHT",
            "outcome": "LIVE_SUCCESS",
            "discoveryMode": discovery,
            "topLevelKeys": list(res.top_level_keys),
            "rateLimitHeaders": res.rate_limit_headers,
            "observationSummary": {
                "serviceNumber": obs.service_number,
                "serviceDate": obs.service_date,
                "destination": obs.destination,
                "status": obs.status.value,
                "scheduledAt": obs.scheduled_at.isoformat() if obs.scheduled_at else None,
                "estimatedAt": obs.estimated_at.isoformat() if obs.estimated_at else None,
                "actualAt": obs.actual_at.isoformat() if obs.actual_at else None,
                "baggageReady": obs.baggage_ready,
                "codeshareAliases": list(obs.codeshare_aliases),
                "isMock": obs.is_mock,
            },
        }
        if inspect_keys:
            out_f["schemaKeys"] = res.schema_shape
        return out_f

    fault = res.fault
    return {
        "provider": "aviationstack",
        "mode": "FLIGHT",
        "outcome": "LIVE_FAULT",
        "topLevelKeys": list(res.top_level_keys),
        "rateLimitHeaders": res.rate_limit_headers,
        "fault": {
            "kind": fault.kind.value if fault else "UNKNOWN",
            "statusCode": fault.status_code if fault else None,
            "message": redact_secrets(fault.message) if fault else "Unknown failure",
            "retryable": fault.retryable if fault else False,
            "retryAfterSeconds": fault.retry_after_seconds if fault else None,
        },
    }


def run_probe(
    mode: str = "both",
    env_file: str | None = None,
    *,
    inspect_keys: bool = False,
    any_flight: bool = False,
    limit: int | None = None,
) -> dict[str, Any]:
    dotenv_vars = _load_dotenv_if_present(Path(env_file) if env_file else None)
    report: dict[str, Any] = {
        "probedAt": datetime.now(IST).isoformat(),
        "mode": mode,
        "results": {},
    }
    if mode in ("train", "both"):
        report["results"]["train"] = probe_train_live(dotenv_vars, inspect_keys=inspect_keys)
    if mode in ("flight", "both"):
        report["results"]["flight"] = probe_flight_live(
            dotenv_vars,
            inspect_keys=inspect_keys,
            any_flight=any_flight,
            limit=limit,
        )
    return json.loads(redact_secrets(json.dumps(report)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Independent redacted live provider probe")
    parser.add_argument("--mode", choices=("train", "flight", "both"), default="both")
    parser.add_argument("--env-file", default=None)
    parser.add_argument(
        "--inspect-keys",
        action="store_true",
        help="Include redacted JSON key paths and value types without raw values or PII",
    )
    parser.add_argument(
        "--any-flight",
        action="store_true",
        help="Omit flight_iata and discover the first arriving flight at dest",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit results returned by flight query (defaults to 1 in discovery mode)",
    )
    args = parser.parse_args(argv)
    report = run_probe(
        mode=args.mode,
        env_file=args.env_file,
        inspect_keys=args.inspect_keys,
        any_flight=args.any_flight,
        limit=args.limit,
    )
    print(redact_secrets(json.dumps(report, indent=2)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
