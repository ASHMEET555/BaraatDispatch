"""Tests for UrllibHttpClient, RailRadar, Aviationstack, PollingPlanner, SourceHealth, live_probe, and v1 contracts."""

from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import threading
import time

from operations import (
    AVIATIONSTACK_POLICY,
    ArrivalObservation,
    ArrivalQuery,
    ArrivalStatus,
    CircuitBreaker,
    FaultKind,
    FreshnessPolicy,
    FrozenClock,
    HttpResponse,
    MockHttpClient,
    Mode,
    PollingPlanner,
    PollingTracker,
    QueryDeduplicator,
    RAILRADAR_POLICY,
    RetryPolicy,
    SourceHealthState,
    TypedFault,
    UrllibHttpClient,
    build_source_health,
    fetch_flight,
    fetch_train,
    normalize,
    parse_quota_remaining,
    parse_retry_after,
    redact_secrets,
)
from operations.live_probe import run_probe


IST = timezone(timedelta(hours=5, minutes=30))
REPO_ROOT = Path(__file__).resolve().parents[3]


def _make_handler(routes: dict[str, tuple[int, dict[str, str], str]]):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path == "/slow":
                time.sleep(0.35)
            status, hdrs, body = routes.get(
                path, (404, {"Content-Type": "application/json"}, '{"error":"missing"}')
            )
            self.send_response(status)
            for k, v in hdrs.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

    return Handler


def test_urllib_http_client_statuses_headers_timeout_and_secret_redaction():
    future_http_date = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=45), usegmt=True)
    routes = {
        "/v1/trains/12919/live": (
            200,
            {
                "Content-Type": "application/json",
                "X-RateLimit-Remaining-Month": "420",
                "X-RateLimit-Remaining-Min": "18",
                "X-Request-Id": "req-rr-1",
            },
            json.dumps(
                {
                    "success": True,
                    "data": {
                        "trainNumber": "12919",
                        "journeyDate": "2026-12-19",
                        "observedAt": "2026-12-19T04:45:00+05:30",
                        "route": [
                            {
                                "stationCode": "NDLS",
                                "stopSequence": 1,
                                "scheduledArrival": "2026-12-19T05:00:00+05:30",
                                "estimatedArrival": "2026-12-19T05:25:00+05:30",
                                "status": "DELAYED",
                                "platform": "3",
                            }
                        ],
                    },
                    "meta": {"requestId": "req-rr-1"},
                }
            ),
        ),
        "/v1/trains/401/live": (401, {"Content-Type": "application/json"}, '{"message":"bad"}'),
        "/v1/trains/429num/live": (
            429,
            {"Retry-After": "12", "X-RateLimit-Remaining-Min": "0"},
            '{"message":"too fast"}',
        ),
        "/v1/trains/429date/live": (
            429,
            {"Retry-After": future_http_date},
            '{"message":"http date"}',
        ),
        "/v1/trains/503/live": (503, {}, "unavailable"),
        "/v1/trains/badjson/live": (200, {}, "{not-json"),
        "/slow": (200, {}, "{}"),
    }
    server = HTTPServer(("127.0.0.1", 0), _make_handler(routes))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"

    try:
        client = UrllibHttpClient()
        no_sleep = RetryPolicy(max_attempts=1, timeout_s=0.15, sleep_fn=lambda _: None)

        # 200 RailRadar live envelope + rate limit headers
        ok_res = fetch_train(
            ArrivalQuery("101", "T1", Mode.TRAIN, "12919", "2026-12-19", "NDLS"),
            client,
            base_url=base,
            api_key="super-secret-railradar-key",
            retry_policy=no_sleep,
        )
        assert ok_res.ok is True and ok_res.observation is not None
        assert ok_res.observation.source == "RAILRADAR"
        assert ok_res.observation.status == ArrivalStatus.DELAYED
        assert ok_res.rate_limit_headers.get("X-RateLimit-Remaining-Month") == "420"
        assert parse_quota_remaining(ok_res.rate_limit_headers) == (420, 18)

        # 401
        r401 = fetch_train(
            ArrivalQuery("101", "T1", Mode.TRAIN, "401", "2026-12-19", "NDLS"),
            client,
            base_url=base,
            api_key="secret-token-xyz",
            retry_policy=no_sleep,
        )
        assert r401.fault is not None and r401.fault.kind == FaultKind.INVALID_CREDENTIALS
        assert "secret-token-xyz" not in r401.fault.message

        # 429 numeric & HTTP-date Retry-After
        r429_num = fetch_train(
            ArrivalQuery("101", "T1", Mode.TRAIN, "429num", "2026-12-19", "NDLS"),
            client,
            base_url=base,
            retry_policy=no_sleep,
        )
        assert r429_num.fault is not None and r429_num.fault.kind == FaultKind.RATE_LIMIT
        assert r429_num.fault.retry_after_seconds == 12

        r429_date = fetch_train(
            ArrivalQuery("101", "T1", Mode.TRAIN, "429date", "2026-12-19", "NDLS"),
            client,
            base_url=base,
            retry_policy=no_sleep,
        )
        assert r429_date.fault is not None and r429_date.fault.retry_after_seconds is not None
        assert r429_date.fault.retry_after_seconds >= 30

        # 503
        r503 = fetch_train(
            ArrivalQuery("101", "T1", Mode.TRAIN, "503", "2026-12-19", "NDLS"),
            client,
            base_url=base,
            retry_policy=no_sleep,
        )
        assert r503.fault is not None and r503.fault.kind == FaultKind.SERVER_ERROR

        # Malformed JSON
        rbad = fetch_train(
            ArrivalQuery("101", "T1", Mode.TRAIN, "badjson", "2026-12-19", "NDLS"),
            client,
            base_url=base,
            retry_policy=no_sleep,
        )
        assert rbad.fault is not None and rbad.fault.kind == FaultKind.SCHEMA_DRIFT

        # Timeout
        try:
            client.get(f"{base}/slow", timeout_s=0.05)
            assert False, "Expected timeout"
        except Exception as exc:
            assert "timed out" in str(exc).lower()

        # Secret redaction helper on access_key and Bearer
        redacted = redact_secrets(
            "GET https://api.aviationstack.com/v1/flights?access_key=my_secret_123&arr_iata=DEL Bearer abc.def.ghi"
        )
        assert "my_secret_123" not in redacted
        assert "abc.def.ghi" not in redacted
        assert "[REDACTED]" in redacted
    finally:
        server.shutdown()
        server.server_close()

    # Unreachable host redacts access_key if present in error
    net_res = fetch_flight(
        ArrivalQuery("101", "F1", Mode.FLIGHT, "AI801", "2026-12-19", "DEL"),
        UrllibHttpClient(),
        base_url="http://nonexistent-host.invalid",
        api_key="avstack-secret-key",
        retry_policy=RetryPolicy(max_attempts=1, timeout_s=2.0, sleep_fn=lambda _: None),
    )
    assert net_res.ok is False and net_res.fault is not None
    assert net_res.fault.kind in (FaultKind.NETWORK_FAILURE, FaultKind.TIMEOUT)
    assert "avstack-secret-key" not in net_res.fault.message


def test_railradar_exceptions_and_error_codes():
    clock = FrozenClock(datetime(2026, 12, 19, 4, 45, tzinfo=IST))
    no_sleep = RetryPolicy(max_attempts=1, sleep_fn=lambda _: None)

    # RailRadar exception (CANCELLED) + repeated station stop_sequence
    rr_cancelled = {
        "success": True,
        "data": {
            "trainNumber": "12919",
            "journeyDate": "2026-12-19",
            "exceptions": [{"type": "CANCELLED", "reason": "Dense fog"}],
            "route": [
                {
                    "stationCode": "NDLS",
                    "stopSequence": 4,
                    "scheduledArrival": "2026-12-19T05:00:00+05:30",
                    "status": "CANCELLED",
                }
            ],
        },
        "meta": {"timestamp": "2026-12-19T04:45:00+05:30"},
    }
    res_c = fetch_train(
        ArrivalQuery("101", "T1", Mode.TRAIN, "12919", "2026-12-19", "NDLS", stop_sequence=4),
        MockHttpClient([HttpResponse(200, rr_cancelled)]),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res_c.ok is True and res_c.observation is not None
    assert res_c.observation.status == ArrivalStatus.CANCELLED
    assert res_c.observation.raw_provenance["stopSequence"] == 4

    # 422 TRAIN_NOT_RUNNING
    res_422 = fetch_train(
        ArrivalQuery("101", "T1", Mode.TRAIN, "12919", "2026-12-19", "NDLS"),
        MockHttpClient(
            [HttpResponse(422, {"success": False, "error": {"code": "TRAIN_NOT_RUNNING", "message": "Does not run today"}})]
        ),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res_422.fault is not None and res_422.fault.kind == FaultKind.TRAIN_NOT_RUNNING

    # 403 HISTORICAL_NOT_INCLUDED -> NO_RESULT
    res_403 = fetch_train(
        ArrivalQuery("101", "T1", Mode.TRAIN, "12919", "2026-12-10", "NDLS"),
        MockHttpClient(
            [HttpResponse(403, {"success": False, "error": {"code": "HISTORICAL_NOT_INCLUDED", "message": "Upgrade plan"}})]
        ),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res_403.fault is not None and res_403.fault.kind == FaultKind.NO_RESULT


def test_aviationstack_envelope_codeshare_landed_and_errors():
    clock = FrozenClock(datetime(2026, 12, 19, 5, 45, tzinfo=IST))
    no_sleep = RetryPolicy(max_attempts=1, sleep_fn=lambda _: None)

    av_landed = {
        "pagination": {"limit": 100, "offset": 0, "count": 1, "total": 1},
        "data": [
            {
                "flight_date": "2026-12-19",
                "flight_status": "landed",
                "arrival": {
                    "iata": "DEL",
                    "terminal": "T3",
                    "gate": "14",
                    "delay": None,
                    "scheduled": "2026-12-19T05:30:00+05:30",
                    "estimated": "2026-12-19T05:40:00+05:30",
                    "actual": "2026-12-19T05:42:00+05:30",
                },
                "flight": {
                    "iata": "LH5102",
                    "number": "5102",
                    "codeshared": {"airline_iata": "AI", "flight_number": "801", "flight_iata": "AI801"},
                },
            }
        ],
    }
    res = fetch_flight(
        ArrivalQuery("101", "F1", Mode.FLIGHT, "LH5102", "2026-12-19", "DEL"),
        MockHttpClient([HttpResponse(200, av_landed)]),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res.ok is True and res.observation is not None
    assert res.observation.source == "AVIATIONSTACK"
    assert res.observation.operating_service == "AI801"
    assert "LH5102" in res.observation.codeshare_aliases
    assert res.observation.status == ArrivalStatus.ARRIVED
    assert res.observation.baggage_ready is False
    assert res.observation.raw_provenance["landedOnly"] is True
    assert res.observation.observed_at is None  # Never substitutes clock.now()

    # Aviationstack error codes
    for code, expected_kind in (
        ("invalid_access_key", FaultKind.INVALID_CREDENTIALS),
        ("usage_limit_reached", FaultKind.RATE_LIMIT),
        ("https_access_restricted", FaultKind.CONFIG_OR_PLAN_RESTRICTED),
    ):
        err_res = fetch_flight(
            ArrivalQuery("101", "F1", Mode.FLIGHT, "AI801", "2026-12-19", "DEL"),
            MockHttpClient([HttpResponse(200, {"error": {"code": code, "message": code}})]),
            retry_policy=no_sleep,
            clock=clock,
        )
        assert err_res.ok is False and err_res.fault is not None
        assert err_res.fault.kind == expected_kind


def test_polling_planner_quota_cadence_and_independent_source_health():
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    clock = FrozenClock(now)
    planner = PollingPlanner()

    train_q = ArrivalQuery("101", "T1", Mode.TRAIN, "12919", "2026-12-19", "NDLS")
    flight_q = ArrivalQuery("101", "F1", Mode.FLIGHT, "AI801", "2026-12-19", "DEL")

    # Near arrival -> near_arrival_interval_s
    near = planner.evaluate_poll(
        train_q,
        policy=RAILRADAR_POLICY,
        eta=now + timedelta(minutes=45),
        clock=clock,
        quota_remaining_month=500,
        quota_remaining_min=10,
    )
    assert near.should_poll is True
    assert near.next_interval_s == RAILRADAR_POLICY.near_arrival_interval_s

    # Monthly reserve reached -> stop polling
    exhausted = planner.evaluate_poll(
        flight_q,
        policy=AVIATIONSTACK_POLICY,
        clock=clock,
        quota_remaining_month=5,
    )
    assert exhausted.should_poll is False
    assert exhausted.reason == "MONTHLY_QUOTA_RESERVE_REACHED"

    # Independent SourceHealth: flight outage/rate-limit leaves train healthy
    train_health = build_source_health(
        mode=Mode.TRAIN,
        provider_name="railradar",
        last_success_at=now - timedelta(minutes=2),
        last_attempt_at=now - timedelta(minutes=2),
        quota_remaining=420,
        clock=clock,
    )
    flight_cb = CircuitBreaker("FLIGHT_ADAPTER", failure_threshold=1)
    flight_cb.record_failure(now)
    flight_health = build_source_health(
        mode=Mode.FLIGHT,
        provider_name="aviationstack",
        last_success_at=now - timedelta(minutes=45),
        last_attempt_at=now,
        consecutive_failures=3,
        last_fault=TypedFault(FaultKind.RATE_LIMIT, "FLIGHT_ADAPTER", "limit", retry_after_seconds=60),
        circuit_breaker=flight_cb,
        quota_remaining=0,
        clock=clock,
    )
    assert train_health.state == SourceHealthState.HEALTHY
    assert flight_health.state == SourceHealthState.CIRCUIT_OPEN
    assert flight_health.manual_recovery_recommended is True


def test_live_probe_missing_env_and_contracts_v1_cross_check(monkeypatch):
    monkeypatch.delenv("TRAIN_API_KEY", raising=False)
    monkeypatch.delenv("FLIGHT_API_KEY", raising=False)
    report = run_probe(mode="both", env_file="__nonexistent__.env")
    assert report["results"]["train"]["outcome"] == "SKIPPED_MISSING_ENV"
    assert report["results"]["flight"]["outcome"] == "SKIPPED_MISSING_ENV"

    # Cross-check contracts/v1/arrival-updated.json against expected-delay.json via normalize()
    arrival_ev = json.loads((REPO_ROOT / "contracts" / "v1" / "arrival-updated.json").read_text(encoding="utf-8"))
    expected_delay = json.loads((REPO_ROOT / "contracts" / "v1" / "expected-delay.json").read_text(encoding="utf-8"))
    p = arrival_ev["payload"]
    obs = ArrivalObservation(
        arrival_id=p["arrivalId"],
        mode=Mode(p["mode"]),
        source=arrival_ev["source"],
        service_number="12301",
        service_date=p["serviceDate"],
        destination=p["destination"],
        scheduled_at=datetime.fromisoformat(p["scheduledAt"]),
        estimated_at=datetime.fromisoformat(p["estimatedAt"]),
        actual_at=None,
        status=ArrivalStatus(p["status"]),
        observed_at=datetime.fromisoformat(arrival_ev["observedAt"]),
        received_at=datetime.fromisoformat(arrival_ev["receivedAt"]),
        sequence=p["sequence"],
        is_mock=True,
    )
    res = normalize(
        obs,
        previous=None,
        policy=FreshnessPolicy(exit_buffer_min=10),
        clock=FrozenClock(datetime.fromisoformat(arrival_ev["observedAt"])),
        wedding_id=arrival_ev["weddingId"],
    )
    assert res.accepted is True
    assert res.readiness is not None
    assert res.readiness.predicted_readiness == datetime.fromisoformat(expected_delay["readyAt"])
    assert parse_retry_after("30") == 30


def test_railradar_future_actual_at_routed_to_estimated_and_status_derived():
    # Regression for 2026-12-18T20:26 IST 12919 live probe
    clock = FrozenClock(datetime(2026, 12, 18, 20, 26, tzinfo=IST))
    tracker = PollingTracker()
    payload = {
        "success": True,
        "data": {
            "trainNumber": "12919",
            "journeyDate": "2026-12-18",
            "observedAt": "2026-12-18T20:24:59+05:30",
            "currentLocation": {
                "segmentProgress": 0.42,
                "speedKmh": 84.5,
                "bearingDegrees": 15.0,
            },
            "route": [
                {
                    "stationCode": "NDLS",
                    "stopSequence": 14,
                    "scheduledAt": "2026-12-19T04:15:00+05:30",
                    "estimatedAt": None,
                    "actualAt": "2026-12-19T04:42:00+05:30",  # Future relative to observedAt!
                }
            ],
        },
        "meta": {"requestId": "req-12919"},
    }
    client = MockHttpClient([HttpResponse(200, payload), HttpResponse(404, {"error": "none"})])
    q = ArrivalQuery("101", "T1", Mode.TRAIN, "12919", "2026-12-18", "NDLS", stop_sequence=14)
    res = fetch_train(q, client, polling_tracker=tracker, clock=clock)
    assert res.ok is True and res.observation is not None
    assert res.observation.actual_at is None
    assert res.observation.estimated_at == datetime(2026, 12, 19, 4, 42, tzinfo=IST)
    assert res.observation.status == ArrivalStatus.DELAYED
    assert res.observation.raw_provenance["currentLocation"]["speedKmh"] == 84.5
    assert res.schema_shape["data.currentLocation.speedKmh"] == "float"
    # Future arrival must NOT mark service terminal in PollingTracker
    res2 = fetch_train(q, client, polling_tracker=tracker, clock=clock)
    assert res2.skipped_completed is False


def test_aviationstack_empty_partial_codeshare_and_validation_error():
    clock = FrozenClock(datetime(2026, 12, 19, 5, 0, tzinfo=IST))
    no_sleep = RetryPolicy(max_attempts=1, sleep_fn=lambda _: None)

    # Empty data[] -> NO_RESULT
    empty_res = fetch_flight(
        ArrivalQuery("101", "F1", Mode.FLIGHT, "AI801", "2026-12-19", "DEL"),
        MockHttpClient([HttpResponse(200, {"pagination": {"count": 0}, "data": []})]),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert empty_res.ok is False and empty_res.fault is not None
    assert empty_res.fault.kind == FaultKind.NO_RESULT

    # Partial/null codeshared + null delay preserved + exact flight_date row preferred
    multi_rows = {
        "data": [
            {
                "flight_date": None,
                "flight_status": "scheduled",
                "arrival": {"iata": "DEL", "delay": None, "scheduled": "2026-12-19T05:30:00+05:30"},
                "flight": {"iata": "AI801", "number": "801", "codeshared": None},
            },
            {
                "flight_date": "2026-12-19",
                "flight_status": "active",
                "arrival": {
                    "iata": "DEL",
                    "terminal": "T3",
                    "delay": None,
                    "scheduled": "2026-12-19T05:30:00+05:30",
                    "estimated": "2026-12-19T05:45:00+05:30",
                },
                "flight": {
                    "iata": "AI801",
                    "number": "801",
                    "codeshared": {"airline_iata": "AI", "flight_number": None},
                },
            },
        ]
    }
    res = fetch_flight(
        ArrivalQuery("101", "F1", Mode.FLIGHT, "AI801", "2026-12-19", "DEL"),
        MockHttpClient([HttpResponse(200, multi_rows)]),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res.ok is True and res.observation is not None
    assert res.observation.status == ArrivalStatus.IN_FLIGHT
    assert res.observation.operating_service == "AI801"
    assert res.observation.raw_provenance["delay"] is None

    # validation_error preserves safe context field names without secrets
    val_err = fetch_flight(
        ArrivalQuery("101", "F1", Mode.FLIGHT, "AI801", "2026-12-19", "DEL"),
        MockHttpClient(
            [
                HttpResponse(
                    422,
                    {
                        "error": {
                            "code": "validation_error",
                            "message": "Invalid flight_date access_key=secret123",
                            "context": {"flight_date": ["invalid"]},
                        }
                    },
                )
            ]
        ),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert val_err.fault is not None and val_err.fault.kind == FaultKind.SCHEMA_DRIFT
    assert "flight_date" in val_err.fault.message
    assert "secret123" not in val_err.fault.message


def test_railradar_scheduled_with_delay_promotes_to_delayed_and_preserves_provider_status():
    clock = FrozenClock(datetime(2026, 12, 18, 20, 38, 4, tzinfo=IST))
    payload = {
        "success": True,
        "data": {
            "trainNumber": "12919",
            "journeyDate": "2026-12-18",
            "observedAt": "2026-12-18T20:38:04+05:30",
            "status": "SCHEDULED",
            "route": [
                {
                    "stationCode": "NDLS",
                    "stopSequence": 14,
                    "scheduledAt": "2026-12-19T04:15:00+05:30",
                    "estimatedAt": "2026-12-19T04:53:00+05:30",
                    "actualAt": None,
                    "status": "SCHEDULED",
                }
            ],
        },
    }
    q = ArrivalQuery("101", "T1", Mode.TRAIN, "12919", "2026-12-18", "NDLS", stop_sequence=14)
    res = fetch_train(q, MockHttpClient([HttpResponse(200, payload)]), clock=clock)
    assert res.ok is True and res.observation is not None
    assert res.observation.status == ArrivalStatus.DELAYED
    assert res.observation.actual_at is None
    assert res.observation.estimated_at == datetime(2026, 12, 19, 4, 53, tzinfo=IST)
    assert res.observation.raw_provenance["providerStatus"] == "SCHEDULED"


def test_flight_discovery_omits_iata_sends_limit_and_matches_across_date_rollover(monkeypatch):
    clock = FrozenClock(datetime(2026, 12, 19, 0, 15, tzinfo=IST))
    captured: dict = {}

    class RecordingClient:
        def get(self, url, *, headers=None, params=None, timeout_s=3.0):
            captured["url"] = url
            captured["params"] = dict(params or {})
            return HttpResponse(
                200,
                {
                    "pagination": {"limit": 1, "offset": 0, "count": 1, "total": 10},
                    "data": [
                        {
                            "flight_date": "2026-12-18",  # UTC vs IST rollover
                            "flight_status": "active",
                            "arrival": {
                                "iata": "DEL",
                                "terminal": "T3",
                                "scheduled": "2026-12-18T19:00:00+00:00",
                                "estimated": "2026-12-18T19:20:00+00:00",
                            },
                            "flight": {"iata": "UK995", "number": "995"},
                        }
                    ],
                },
            )

    res = fetch_flight(
        ArrivalQuery("101", "F1", Mode.FLIGHT, "MATCH_FIRST", "2026-12-19", "DEL"),
        RecordingClient(),
        api_key="test-key-xyz",
        limit=1,
        match_first=True,
        clock=clock,
    )
    assert res.ok is True and res.observation is not None
    assert "flight_iata" not in captured["params"]
    assert "flight_number" not in captured["params"]
    assert captured["params"]["arr_iata"] == "DEL"
    assert captured["params"]["limit"] == 1
    assert res.observation.service_number == "UK995"
    assert res.observation.status == ArrivalStatus.IN_FLIGHT

    # live_probe discovery + --inspect-keys outputs schemaKeys with types only
    monkeypatch.setenv("FLIGHT_API_KEY", "test-key-xyz")
    monkeypatch.delenv("FLIGHT_PROBE_IATA", raising=False)
    monkeypatch.setattr("operations.live_probe.UrllibHttpClient", lambda: RecordingClient())
    report = run_probe(mode="flight", env_file="__none__.env", inspect_keys=True, any_flight=True)
    flight_res = report["results"]["flight"]
    assert flight_res["outcome"] == "LIVE_SUCCESS"
    assert flight_res["discoveryMode"] is True
    assert flight_res["schemaKeys"]["data[].flight.iata"] == "str"
    assert "UK995" not in json.dumps(flight_res["schemaKeys"])
    assert "test-key-xyz" not in json.dumps(report)


