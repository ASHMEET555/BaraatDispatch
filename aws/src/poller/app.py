"""C4 Scheduled Ingestion Lambda: polls train/flight adapters via operations package and emits EventBridge events."""

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

import boto3
from operations import (
    ArrivalQuery,
    FreshnessPolicy,
    HttpNetworkError,
    HttpResponse,
    HttpTimeoutError,
    MockHttpClient,
    Mode,
    SystemClock,
    fetch_flight,
    fetch_train,
    normalize,
)

_ssm = boto3.client("ssm")
_events = boto3.client("events")


class _UrllibHttpClient:
    """Minimal HttpClient implementation using Python stdlib urllib."""

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        timeout_s: float = 3.0,
    ) -> HttpResponse:
        if params:
            qs = "&".join(f"{k}={v}" for k, v in params.items())
            url = f"{url}?{qs}"
        req = urllib.request.Request(url, headers=headers or {}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = resp.read().decode("utf-8")
                return HttpResponse(status_code=resp.status, body=json.loads(raw) if raw else {}, headers=dict(resp.headers))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="ignore")
            return HttpResponse(status_code=exc.code, body=raw, headers=dict(exc.headers))
        except TimeoutError as exc:
            raise HttpTimeoutError(str(exc)) from exc
        except Exception as exc:
            raise HttpNetworkError(str(exc)) from exc


def _get_param(name: str) -> str:
    try:
        return _ssm.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]
    except Exception:
        return "MOCK_UNSET"


def lambda_handler(event: dict[str, Any], context: object) -> dict[str, Any]:
    stage = os.environ.get("STAGE", "staging")
    wedding_id = str(event.get("weddingId", "101"))
    train_key = _get_param(f"/baraat-dispatch/{stage}/train-api-key")
    flight_key = _get_param(f"/baraat-dispatch/{stage}/flight-api-key")

    use_mock = bool(event.get("useMock", True)) or train_key.startswith("MOCK_") or flight_key.startswith("MOCK_")
    clock = SystemClock()
    policy = FreshnessPolicy()
    now_iso = datetime.now(timezone.utc).isoformat()

    if use_mock:
        mock_train = {
            "trainNumber": "12301",
            "serviceDate": "2026-12-19",
            "stationCode": "NDLS",
            "status": "DELAYED",
            "scheduledAt": "2026-12-19T05:00:00+05:30",
            "estimatedAt": "2026-12-19T05:45:00+05:30",
            "observedAt": now_iso,
            "sequence": 17,
            "isMock": True,
            "source": "MOCK_POLLER",
        }
        mock_flight = {
            "operatingService": "AI101",
            "serviceDate": "2026-12-19",
            "destination": "DEL",
            "status": "ON_TIME",
            "scheduledAt": "2026-12-19T05:30:00+05:30",
            "estimatedAt": "2026-12-19T05:30:00+05:30",
            "observedAt": now_iso,
            "isMock": True,
            "source": "MOCK_POLLER",
        }
        client = MockHttpClient(
            responses=[
                HttpResponse(status_code=200, body=mock_train),
                HttpResponse(status_code=200, body=mock_flight),
            ]
        )
    else:
        client = _UrllibHttpClient()

    train_res = fetch_train(
        ArrivalQuery(
            wedding_id=wedding_id,
            arrival_id="T1",
            mode=Mode.TRAIN,
            service_number=str(event.get("trainNumber", "12919")),
            service_date=str(event.get("serviceDate", datetime.now(timezone.utc).strftime("%Y-%m-%d"))),
            destination="NDLS",
            stop_sequence=1,
        ),
        client=client,
        api_key=train_key,
    )
    flight_res = fetch_flight(
        ArrivalQuery(
            wedding_id=wedding_id,
            arrival_id="F1",
            mode=Mode.FLIGHT,
            service_number=str(event.get("flightNumber", "6E246")),
            service_date=str(event.get("serviceDate", datetime.now(timezone.utc).strftime("%Y-%m-%d"))),
            destination="DEL",
        ),
        client=client,
        api_key=flight_key,
        free_tier_mode=True,
        limit=1,
    )

    emitted = []
    for label, res in (("train", train_res), ("flight", flight_res)):
        if res.ok and res.observation:
            norm = normalize(res.observation, previous=None, policy=policy, clock=clock)
            if norm.accepted and norm.event:
                evt_detail = {
                    "schemaVersion": norm.event.schema_version,
                    "eventId": f"ingest-{label}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
                    "weddingId": wedding_id,
                    "type": norm.event.event_type,
                    "source": "MOCK_POLLER" if use_mock else norm.event.source,
                    "observedAt": norm.event.observed_at.isoformat() if norm.event.observed_at else now_iso,
                    "payload": norm.event.payload,
                }
                if event.get("publishEvents", True):
                    _events.put_events(
                        Entries=[
                            {
                                "Source": "baraat.dispatch.ingestion",
                                "DetailType": "ARRIVAL_UPDATED",
                                "Detail": json.dumps(evt_detail),
                            }
                        ]
                    )
                emitted.append(evt_detail["eventId"])

    return {
        "status": "ok",
        "useMock": use_mock,
        "trainOk": train_res.ok,
        "trainFault": train_res.fault.message if (not train_res.ok and train_res.fault) else None,
        "flightOk": flight_res.ok,
        "flightFault": flight_res.fault.message if (not flight_res.ok and flight_res.fault) else None,
        "emittedEvents": emitted,
    }
