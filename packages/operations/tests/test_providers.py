"""Tests for train and flight provider adapters (T06, T08)."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from operations import (
    ArrivalQuery,
    ArrivalStatus,
    CircuitBreaker,
    FaultKind,
    FrozenClock,
    HttpNetworkError,
    HttpResponse,
    HttpTimeoutError,
    MockHttpClient,
    Mode,
    QueryDeduplicator,
    RetryPolicy,
    fetch_flight,
    fetch_train,
)

IST = timezone(timedelta(hours=5, minutes=30))
FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "wedding_101_g1.json"


def _load_fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _train_query() -> ArrivalQuery:
    return ArrivalQuery(
        wedding_id="101",
        arrival_id="T1",
        mode=Mode.TRAIN,
        service_number="12301",
        service_date="2026-12-18",
        destination="NDLS",
        stop_sequence=1,
    )


def _flight_query() -> ArrivalQuery:
    return ArrivalQuery(
        wedding_id="101",
        arrival_id="F1",
        mode=Mode.FLIGHT,
        service_number="AI-801",
        service_date="2026-12-19",
        destination="DEL",
        operating_carrier="AI",
    )


def test_fetch_train_success_and_mock_flag():
    fixture = _load_fixture()
    clock = FrozenClock(datetime(2026, 12, 19, 4, 45, tzinfo=IST))
    client = MockHttpClient([HttpResponse(200, fixture["redactedTrainSample"])])

    res = fetch_train(_train_query(), client, clock=clock)
    assert res.ok is True
    assert res.observation is not None
    assert res.observation.is_mock is True
    assert res.observation.source == "MOCK_TRAIN_API"
    assert res.observation.status == ArrivalStatus.DELAYED
    assert res.observation.terminal_or_platform == "Gate 2"
    assert res.observation.raw_provenance["overnight"] is True


def test_fetch_flight_success_and_codeshare_and_baggage():
    fixture = _load_fixture()
    clock = FrozenClock(datetime(2026, 12, 19, 4, 45, tzinfo=IST))
    client = MockHttpClient([HttpResponse(200, fixture["redactedFlightSample"])])

    res = fetch_flight(_flight_query(), client, clock=clock)
    assert res.ok is True
    assert res.observation is not None
    assert res.observation.is_mock is True
    assert res.observation.operating_service == "AI-801"
    assert "LH-5102" in res.observation.codeshare_aliases
    assert res.observation.baggage_ready is False


def test_fetch_train_401_429_5xx_timeout_malformed_and_circuit_breaker():
    clock = FrozenClock(datetime(2026, 12, 19, 4, 45, tzinfo=IST))
    no_sleep = RetryPolicy(max_attempts=2, base_delay_s=0.0, jitter_s=0.0, sleep_fn=lambda _: None)

    # 401 invalid credentials -> non-retryable
    res_401 = fetch_train(
        _train_query(),
        MockHttpClient([HttpResponse(401, {"error": "unauthorized"})]),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res_401.ok is False
    assert res_401.fault is not None
    assert res_401.fault.kind == FaultKind.INVALID_CREDENTIALS
    assert res_401.fault.retryable is False

    # 429 rate limit with Retry-After -> retries up to max_attempts
    res_429 = fetch_train(
        _train_query(),
        MockHttpClient(
            [
                HttpResponse(429, {"error": "slow down"}, headers={"Retry-After": "2"}),
                HttpResponse(429, {"error": "still limited"}, headers={"Retry-After": "2"}),
            ]
        ),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res_429.ok is False
    assert res_429.fault is not None
    assert res_429.fault.kind == FaultKind.RATE_LIMIT
    assert res_429.fault.retry_after_seconds == 2

    # 5xx server error -> trips independent circuit breaker
    cb = CircuitBreaker(provider="TRAIN_ADAPTER", failure_threshold=2, recovery_timeout_s=60.0)
    for _ in range(2):
        res_500 = fetch_train(
            _train_query(),
            MockHttpClient([HttpResponse(503, {"error": "down"}), HttpResponse(503, {"error": "down"})]),
            retry_policy=no_sleep,
            circuit_breaker=cb,
            clock=clock,
        )
        assert res_500.fault is not None and res_500.fault.kind == FaultKind.SERVER_ERROR

    res_open = fetch_train(
        _train_query(),
        MockHttpClient([]),
        retry_policy=no_sleep,
        circuit_breaker=cb,
        clock=clock,
    )
    assert res_open.ok is False
    assert res_open.fault is not None
    assert res_open.fault.kind == FaultKind.CIRCUIT_OPEN

    # Malformed payload -> SCHEMA_DRIFT
    res_bad = fetch_train(
        _train_query(),
        MockHttpClient([HttpResponse(200, "not-valid-json{")]),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res_bad.fault is not None and res_bad.fault.kind == FaultKind.SCHEMA_DRIFT

    # Timeout -> TIMEOUT
    res_timeout = fetch_train(
        _train_query(),
        MockHttpClient([HttpTimeoutError("timed out"), HttpTimeoutError("timed out")]),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res_timeout.fault is not None and res_timeout.fault.kind == FaultKind.TIMEOUT

    # Network error -> NETWORK_FAILURE
    res_net = fetch_flight(
        _flight_query(),
        MockHttpClient([HttpNetworkError("dns failed"), HttpNetworkError("dns failed")]),
        retry_policy=no_sleep,
        clock=clock,
    )
    assert res_net.fault is not None and res_net.fault.kind == FaultKind.NETWORK_FAILURE


def test_query_deduplicator_caches_shared_service():
    fixture = _load_fixture()
    clock = FrozenClock(datetime(2026, 12, 19, 4, 45, tzinfo=IST))
    dedup = QueryDeduplicator(ttl_s=30.0)
    client = MockHttpClient([HttpResponse(200, fixture["redactedFlightSample"])])

    r1 = fetch_flight(_flight_query(), client, deduplicator=dedup, clock=clock)
    r2 = fetch_flight(_flight_query(), client, deduplicator=dedup, clock=clock)
    assert r1.ok is True and r1.deduplicated is False
    assert r2.ok is True and r2.deduplicated is True
