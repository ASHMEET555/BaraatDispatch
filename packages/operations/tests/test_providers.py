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
    PollingTracker,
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

    # Codeshare marketing alias deduplicates to the same operating flight
    codeshare_query = ArrivalQuery(
        wedding_id="101",
        arrival_id="F1",
        mode=Mode.FLIGHT,
        service_number="LH-5102",
        service_date="2026-12-19",
        destination="DEL",
    )
    r3 = fetch_flight(codeshare_query, client, deduplicator=dedup, clock=clock)
    assert r3.ok is True and r3.deduplicated is True
    assert r3.observation is not None and r3.observation.operating_service == "AI-801"


def test_repeated_station_names_and_stop_polling_completed():
    clock = FrozenClock(datetime(2026, 12, 19, 4, 45, tzinfo=IST))
    repeated_payload = {
        "source": "MOCK_TRAIN_API",
        "isMock": True,
        "trainNumber": "12301",
        "originServiceDate": "2026-12-18",
        "observedAt": "2026-12-19T04:45:00+05:30",
        "stops": [
            {
                "stationCode": "NDLS",
                "stopSequence": 1,
                "scheduledAt": "2026-12-19T04:00:00+05:30",
                "estimatedAt": "2026-12-19T04:05:00+05:30",
                "status": "ARRIVED",
            },
            {
                "stationCode": "NDLS",
                "stopSequence": 5,
                "scheduledAt": "2026-12-19T05:00:00+05:30",
                "estimatedAt": "2026-12-19T05:10:00+05:30",
                "actualAt": "2026-12-19T05:10:00+05:30",
                "status": "ARRIVED",
                "platform": "Gate 2",
            },
        ],
    }

    # Ambiguous repeated station without stop_sequence -> NO_RESULT
    ambiguous = ArrivalQuery(
        wedding_id="101",
        arrival_id="T1",
        mode=Mode.TRAIN,
        service_number="12301",
        service_date="2026-12-18",
        destination="NDLS",
    )
    res_amb = fetch_train(
        ambiguous, MockHttpClient([HttpResponse(200, repeated_payload)]), clock=clock
    )
    assert res_amb.ok is False and res_amb.fault is not None
    assert res_amb.fault.kind == FaultKind.NO_RESULT

    # Disambiguated by stop_sequence=5 + stops polling once ARRIVED with actualAt
    tracker = PollingTracker()
    specific = ArrivalQuery(
        wedding_id="101",
        arrival_id="T1",
        mode=Mode.TRAIN,
        service_number="12301",
        service_date="2026-12-18",
        destination="NDLS",
        stop_sequence=5,
    )
    client = MockHttpClient([HttpResponse(200, repeated_payload)])
    r_first = fetch_train(specific, client, polling_tracker=tracker, clock=clock)
    assert r_first.ok is True and r_first.skipped_completed is False
    r_second = fetch_train(specific, client, polling_tracker=tracker, clock=clock)
    assert r_second.ok is True and r_second.skipped_completed is True


def test_flight_landed_does_not_mark_baggage_ready_and_missing_timestamps_stay_none():
    clock = FrozenClock(datetime(2026, 12, 19, 6, 0, tzinfo=IST))
    tracker = PollingTracker()
    landed_payload = {
        "source": "MOCK_FLIGHT_API",
        "isMock": True,
        "operatingService": "AI-801",
        "serviceDate": "2026-12-19",
        "destination": "DEL",
        "terminal": "T3",
        "status": "LANDED",
        "actualAt": "2026-12-19T05:55:00+05:30",
        # observedAt and estimatedAt omitted -> must remain None, not substituted
    }
    client = MockHttpClient(
        [
            HttpResponse(200, landed_payload),
            HttpResponse(404, {"error": "not found"}),
        ]
    )
    r1 = fetch_flight(_flight_query(), client, polling_tracker=tracker, clock=clock)
    assert r1.ok is True and r1.observation is not None
    assert r1.observation.status == ArrivalStatus.ARRIVED
    assert r1.observation.baggage_ready is False
    assert r1.observation.raw_provenance["landedOnly"] is True
    assert r1.observation.observed_at is None
    assert r1.observation.estimated_at is None
    # Because baggage is not ready, flight polling is NOT stopped
    r2 = fetch_flight(_flight_query(), client, polling_tracker=tracker, clock=clock)
    assert r2.skipped_completed is False
    assert r2.fault is not None and r2.fault.kind == FaultKind.NO_RESULT


def test_independent_circuit_breakers_train_vs_flight():
    fixture = _load_fixture()
    clock = FrozenClock(datetime(2026, 12, 19, 4, 45, tzinfo=IST))
    no_sleep = RetryPolicy(max_attempts=1, base_delay_s=0.0, jitter_s=0.0, sleep_fn=lambda _: None)
    train_cb = CircuitBreaker(provider="TRAIN_ADAPTER", failure_threshold=1)
    flight_cb = CircuitBreaker(provider="FLIGHT_ADAPTER", failure_threshold=1)

    fetch_train(
        _train_query(),
        MockHttpClient([HttpResponse(503, {"error": "down"})]),
        retry_policy=no_sleep,
        circuit_breaker=train_cb,
        clock=clock,
    )
    assert train_cb.is_open(clock.now()) is True
    assert flight_cb.is_open(clock.now()) is False

    flight_ok = fetch_flight(
        _flight_query(),
        MockHttpClient([HttpResponse(200, fixture["redactedFlightSample"])]),
        retry_policy=no_sleep,
        circuit_breaker=flight_cb,
        clock=clock,
    )
    assert flight_ok.ok is True
