"""Train and flight provider adapters with bounded retries, circuit breakers, and mock fixtures."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import random
import time
from typing import Any, Callable, Mapping, Protocol

from .models import (
    ArrivalObservation,
    ArrivalQuery,
    ArrivalStatus,
    Clock,
    FaultKind,
    FetchResult,
    Mode,
    SystemClock,
    TypedFault,
)


@dataclass(frozen=True)
class HttpResponse:
    status_code: int
    body: str | dict[str, Any]
    headers: Mapping[str, str] = field(default_factory=dict)


class HttpClient(Protocol):
    """Injectable HTTP client protocol (no AWS or global secrets inside package)."""

    def get(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        timeout_s: float = 3.0,
    ) -> HttpResponse: ...


class HttpTimeoutError(Exception):
    pass


class HttpNetworkError(Exception):
    pass


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    timeout_s: float = 3.0
    base_delay_s: float = 0.1
    max_delay_s: float = 1.0
    jitter_s: float = 0.05
    sleep_fn: Callable[[float], None] = time.sleep

    def compute_delay(self, attempt: int, retry_after_s: int | None = None) -> float:
        if retry_after_s is not None and retry_after_s > 0:
            return min(float(retry_after_s), self.max_delay_s)
        exp = self.base_delay_s * (2 ** max(0, attempt - 1))
        jitter = random.uniform(0.0, self.jitter_s) if self.jitter_s > 0 else 0.0
        return min(exp + jitter, self.max_delay_s)


@dataclass
class CircuitBreaker:
    provider: str
    failure_threshold: int = 3
    recovery_timeout_s: float = 60.0
    _consecutive_failures: int = 0
    _opened_at: datetime | None = None

    def is_open(self, now: datetime) -> bool:
        if self._opened_at is None:
            return False
        if (now - self._opened_at).total_seconds() >= self.recovery_timeout_s:
            return False
        return True

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._opened_at = None

    def record_failure(self, now: datetime) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self.failure_threshold:
            self._opened_at = now


@dataclass
class QueryDeduplicator:
    ttl_s: float = 15.0
    _cache: dict[tuple[str, str, str, str], tuple[datetime, FetchResult]] = field(
        default_factory=dict
    )

    def _candidate_keys(self, query: ArrivalQuery) -> list[tuple[str, str, str, str]]:
        svc = query.service_number.upper()
        keys = [(query.mode.value, svc, query.service_date, query.destination.upper())]
        if query.operating_carrier:
            carrier = query.operating_carrier.upper()
            if not svc.startswith(carrier):
                keys.append(
                    (
                        query.mode.value,
                        f"{carrier}-{svc}",
                        query.service_date,
                        query.destination.upper(),
                    )
                )
        return keys

    def get(self, query: ArrivalQuery, now: datetime) -> FetchResult | None:
        for k in self._candidate_keys(query):
            entry = self._cache.get(k)
            if entry is None:
                continue
            cached_at, result = entry
            if (now - cached_at).total_seconds() <= self.ttl_s:
                return FetchResult(
                    ok=result.ok,
                    observation=result.observation,
                    fault=result.fault,
                    deduplicated=True,
                )
            self._cache.pop(k, None)
        return None

    def put(self, query: ArrivalQuery, now: datetime, result: FetchResult) -> None:
        if not result.ok or result.observation is None:
            return
        obs = result.observation
        tokens = {query.service_number.upper(), obs.service_number.upper()}
        if obs.operating_service:
            tokens.add(obs.operating_service.upper())
        for alias in obs.codeshare_aliases:
            tokens.add(alias.upper())
        for token in tokens:
            k = (query.mode.value, token, query.service_date, query.destination.upper())
            self._cache[k] = (now, result)


@dataclass
class PollingTracker:
    """Tracks completed services so adapters stop polling terminal trains/flights."""

    _completed: dict[tuple[str, str, str, str], ArrivalObservation] = field(
        default_factory=dict
    )

    def _key(self, mode: Mode, service_number: str, service_date: str, destination: str) -> tuple[str, str, str, str]:
        return (mode.value, service_number.upper(), service_date, destination.upper())

    def get_completed(self, query: ArrivalQuery) -> ArrivalObservation | None:
        return self._completed.get(
            self._key(query.mode, query.service_number, query.service_date, query.destination)
        )

    def is_terminal(self, obs: ArrivalObservation) -> bool:
        if obs.status in {
            ArrivalStatus.CANCELLED,
            ArrivalStatus.DIVERTED,
            ArrivalStatus.SKIPPED_STOP,
        }:
            return True
        if obs.status == ArrivalStatus.ARRIVED and obs.actual_at is not None:
            if obs.mode == Mode.TRAIN:
                return True
            if obs.mode == Mode.FLIGHT and obs.baggage_ready:
                return True
        return False

    def record(self, query: ArrivalQuery, obs: ArrivalObservation) -> None:
        if not self.is_terminal(obs):
            return
        tokens = {query.service_number, obs.service_number}
        if obs.operating_service:
            tokens.add(obs.operating_service)
        tokens.update(obs.codeshare_aliases)
        for token in tokens:
            self._completed[
                self._key(obs.mode, token, query.service_date, query.destination)
            ] = obs


def _parse_dt(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        raise ValueError(f"Expected ISO-8601 string, got {type(value).__name__}")
    return datetime.fromisoformat(value)


def _parse_json(body: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(body, dict):
        return body
    if isinstance(body, str):
        parsed = json.loads(body)
        if not isinstance(parsed, dict):
            raise ValueError("Top-level JSON must be an object")
        return parsed
    raise ValueError("Unsupported response body type")


def _parse_retry_after(headers: Mapping[str, str]) -> int | None:
    for k, v in headers.items():
        if k.lower() == "retry-after":
            try:
                return int(v.strip())
            except ValueError:
                return None
    return None


def _execute_with_resilience(
    *,
    provider_name: str,
    url: str,
    params: Mapping[str, Any],
    headers: Mapping[str, str] | None,
    client: HttpClient,
    retry_policy: RetryPolicy,
    circuit_breaker: CircuitBreaker | None,
    clock: Clock,
) -> tuple[dict[str, Any] | None, TypedFault | None]:
    now = clock.now()
    if circuit_breaker and circuit_breaker.is_open(now):
        return None, TypedFault(
            kind=FaultKind.CIRCUIT_OPEN,
            provider=provider_name,
            message="Circuit breaker open; skipping live call.",
            retryable=True,
        )

    last_fault: TypedFault | None = None
    for attempt in range(1, retry_policy.max_attempts + 1):
        try:
            resp = client.get(
                url,
                headers=headers,
                params=params,
                timeout_s=retry_policy.timeout_s,
            )
        except (TimeoutError, HttpTimeoutError) as exc:
            last_fault = TypedFault(
                kind=FaultKind.TIMEOUT,
                provider=provider_name,
                message=f"Request timed out: {exc}",
                retryable=True,
            )
        except (ConnectionError, OSError, HttpNetworkError) as exc:
            last_fault = TypedFault(
                kind=FaultKind.NETWORK_FAILURE,
                provider=provider_name,
                message=f"Network error: {exc}",
                retryable=True,
            )
        else:
            code = resp.status_code
            if code in (401, 403):
                if circuit_breaker:
                    circuit_breaker.record_failure(clock.now())
                return None, TypedFault(
                    kind=FaultKind.INVALID_CREDENTIALS,
                    provider=provider_name,
                    message="Provider rejected credentials.",
                    status_code=code,
                    retryable=False,
                )
            if code == 404:
                if circuit_breaker:
                    circuit_breaker.record_success()
                return None, TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider=provider_name,
                    message="Service or stop not found.",
                    status_code=code,
                    retryable=False,
                )
            if code == 429:
                retry_after = _parse_retry_after(resp.headers)
                last_fault = TypedFault(
                    kind=FaultKind.RATE_LIMIT,
                    provider=provider_name,
                    message="Provider rate limit exceeded.",
                    status_code=code,
                    retryable=True,
                    retry_after_seconds=retry_after,
                )
            elif 500 <= code < 600:
                last_fault = TypedFault(
                    kind=FaultKind.SERVER_ERROR,
                    provider=provider_name,
                    message=f"Provider returned {code}.",
                    status_code=code,
                    retryable=True,
                )
            elif 200 <= code < 300:
                try:
                    data = _parse_json(resp.body)
                except (ValueError, json.JSONDecodeError) as exc:
                    if circuit_breaker:
                        circuit_breaker.record_failure(clock.now())
                    return None, TypedFault(
                        kind=FaultKind.SCHEMA_DRIFT,
                        provider=provider_name,
                        message=f"Malformed JSON payload: {exc}",
                        status_code=code,
                        retryable=False,
                    )
                if circuit_breaker:
                    circuit_breaker.record_success()
                return data, None
            else:
                return None, TypedFault(
                    kind=FaultKind.SCHEMA_DRIFT,
                    provider=provider_name,
                    message=f"Unexpected HTTP status {code}.",
                    status_code=code,
                    retryable=False,
                )

        if attempt < retry_policy.max_attempts and last_fault and last_fault.retryable:
            delay = retry_policy.compute_delay(attempt, last_fault.retry_after_seconds)
            if delay > 0:
                retry_policy.sleep_fn(delay)

    if circuit_breaker and last_fault:
        circuit_breaker.record_failure(clock.now())
    return None, last_fault


def fetch_train(
    query: ArrivalQuery,
    client: HttpClient,
    *,
    base_url: str = "https://train-provider.redacted.invalid",
    headers: Mapping[str, str] | None = None,
    retry_policy: RetryPolicy | None = None,
    circuit_breaker: CircuitBreaker | None = None,
    deduplicator: QueryDeduplicator | None = None,
    polling_tracker: PollingTracker | None = None,
    clock: Clock | None = None,
) -> FetchResult:
    """Fetch and map a train arrival observation or typed fault."""
    clk = clock or SystemClock()
    now = clk.now()
    if polling_tracker:
        completed_obs = polling_tracker.get_completed(query)
        if completed_obs is not None:
            return FetchResult(
                ok=True,
                observation=completed_obs,
                skipped_completed=True,
            )

    if deduplicator:
        cached = deduplicator.get(query, now)
        if cached is not None:
            return cached

    policy = retry_policy or RetryPolicy()
    params = {
        "trainNumber": query.service_number,
        "originServiceDate": query.service_date,
        "destination": query.destination,
    }
    if query.stop_sequence is not None:
        params["stopSequence"] = query.stop_sequence

    data, fault = _execute_with_resilience(
        provider_name="TRAIN_ADAPTER",
        url=f"{base_url.rstrip('/')}/trains/status",
        params=params,
        headers=headers,
        client=client,
        retry_policy=policy,
        circuit_breaker=circuit_breaker,
        clock=clk,
    )
    if fault is not None or data is None:
        return FetchResult(ok=False, fault=fault)

    try:
        resp_train = data.get("trainNumber")
        if resp_train is not None and str(resp_train) != query.service_number:
            return FetchResult(
                ok=False,
                fault=TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider="TRAIN_ADAPTER",
                    message=f"Mismatched train number {resp_train} for query {query.service_number}.",
                    retryable=False,
                ),
            )
        resp_date = data.get("originServiceDate")
        if resp_date is not None and str(resp_date) != query.service_date:
            return FetchResult(
                ok=False,
                fault=TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider="TRAIN_ADAPTER",
                    message=f"Mismatched origin service date {resp_date} for query {query.service_date}.",
                    retryable=False,
                ),
            )

        stops = data.get("stops")
        stop_record: dict[str, Any] = data
        if isinstance(stops, list):
            matched = [
                s
                for s in stops
                if str(s.get("stationCode", "")).upper() == query.destination.upper()
                and (
                    query.stop_sequence is None
                    or s.get("stopSequence") == query.stop_sequence
                )
            ]
            if not matched:
                return FetchResult(
                    ok=False,
                    fault=TypedFault(
                        kind=FaultKind.NO_RESULT,
                        provider="TRAIN_ADAPTER",
                        message=f"Destination stop {query.destination} not found in train route.",
                        retryable=False,
                    ),
                )
            if len(matched) > 1 and query.stop_sequence is None:
                return FetchResult(
                    ok=False,
                    fault=TypedFault(
                        kind=FaultKind.NO_RESULT,
                        provider="TRAIN_ADAPTER",
                        message=f"Multiple stops match {query.destination}; stop_sequence is required.",
                        retryable=False,
                    ),
                )
            stop_record = matched[0]
        elif (
            data.get("stationCode") is not None
            and str(data.get("stationCode")).upper() != query.destination.upper()
        ):
            return FetchResult(
                ok=False,
                fault=TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider="TRAIN_ADAPTER",
                    message=f"Destination stop {query.destination} did not match response.",
                    retryable=False,
                ),
            )

        # Missing timestamps remain None (unknown); never substitute current time or 0 delay
        scheduled_at = _parse_dt(stop_record.get("scheduledAt"))
        estimated_at = _parse_dt(stop_record.get("estimatedAt"))
        actual_at = _parse_dt(stop_record.get("actualAt"))
        observed_at = _parse_dt(data.get("observedAt"))
        raw_status = str(stop_record.get("status", data.get("status", "UNKNOWN"))).upper()
        status = ArrivalStatus(raw_status)
        source = str(data.get("source", "LIVE_TRAIN_API"))
        is_mock = bool(data.get("isMock", False))
    except (KeyError, ValueError, TypeError) as exc:
        return FetchResult(
            ok=False,
            fault=TypedFault(
                kind=FaultKind.SCHEMA_DRIFT,
                provider="TRAIN_ADAPTER",
                message=f"Train payload schema error: {exc}",
                retryable=False,
            ),
        )

    obs = ArrivalObservation(
        arrival_id=query.arrival_id,
        mode=Mode.TRAIN,
        source=source,
        service_number=str(data.get("trainNumber", query.service_number)),
        service_date=str(data.get("originServiceDate", query.service_date)),
        destination=query.destination.upper(),
        scheduled_at=scheduled_at,
        estimated_at=estimated_at,
        actual_at=actual_at,
        status=status,
        observed_at=observed_at,
        received_at=now,
        sequence=data.get("sequence"),
        terminal_or_platform=stop_record.get("platform"),
        is_mock=is_mock,
        raw_provenance={
            "overnight": bool(data.get("overnight", False)),
            "stopSequence": stop_record.get("stopSequence"),
        },
    )
    res = FetchResult(ok=True, observation=obs)
    if deduplicator:
        deduplicator.put(query, now, res)
    if polling_tracker:
        polling_tracker.record(query, obs)
    return res


def fetch_flight(
    query: ArrivalQuery,
    client: HttpClient,
    *,
    base_url: str = "https://flight-provider.redacted.invalid",
    headers: Mapping[str, str] | None = None,
    retry_policy: RetryPolicy | None = None,
    circuit_breaker: CircuitBreaker | None = None,
    deduplicator: QueryDeduplicator | None = None,
    polling_tracker: PollingTracker | None = None,
    clock: Clock | None = None,
) -> FetchResult:
    """Fetch and map a flight arrival observation or typed fault."""
    clk = clock or SystemClock()
    now = clk.now()
    if polling_tracker:
        completed_obs = polling_tracker.get_completed(query)
        if completed_obs is not None:
            return FetchResult(
                ok=True,
                observation=completed_obs,
                skipped_completed=True,
            )

    if deduplicator:
        cached = deduplicator.get(query, now)
        if cached is not None:
            return cached

    policy = retry_policy or RetryPolicy()
    params = {
        "flightNumber": query.service_number,
        "serviceDate": query.service_date,
        "destination": query.destination,
    }
    if query.operating_carrier:
        params["operatingCarrier"] = query.operating_carrier

    data, fault = _execute_with_resilience(
        provider_name="FLIGHT_ADAPTER",
        url=f"{base_url.rstrip('/')}/flights/status",
        params=params,
        headers=headers,
        client=client,
        retry_policy=policy,
        circuit_breaker=circuit_breaker,
        clock=clk,
    )
    if fault is not None or data is None:
        return FetchResult(ok=False, fault=fault)

    try:
        flight_record: dict[str, Any] = data
        if isinstance(data.get("flights"), list):
            q_svc = query.service_number.upper()
            matched_flights = [
                f
                for f in data["flights"]
                if str(f.get("destination", "")).upper() == query.destination.upper()
                and str(f.get("serviceDate", query.service_date)) == query.service_date
                and (
                    str(f.get("operatingService", "")).upper() == q_svc
                    or q_svc in [str(a).upper() for a in f.get("codeshareAliases", [])]
                )
            ]
            if not matched_flights:
                return FetchResult(
                    ok=False,
                    fault=TypedFault(
                        kind=FaultKind.NO_RESULT,
                        provider="FLIGHT_ADAPTER",
                        message=f"No matching operating flight for {query.service_number} at {query.destination}.",
                        retryable=False,
                    ),
                )
            flight_record = matched_flights[0]

        resp_dest = flight_record.get("destination")
        if resp_dest is not None and str(resp_dest).upper() != query.destination.upper():
            return FetchResult(
                ok=False,
                fault=TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider="FLIGHT_ADAPTER",
                    message=f"Mismatched destination airport {resp_dest} for query {query.destination}.",
                    retryable=False,
                ),
            )
        resp_date = flight_record.get("serviceDate")
        if resp_date is not None and str(resp_date) != query.service_date:
            return FetchResult(
                ok=False,
                fault=TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider="FLIGHT_ADAPTER",
                    message=f"Mismatched service date {resp_date} for query {query.service_date}.",
                    retryable=False,
                ),
            )

        # Missing timestamps remain None (unknown); never substitute current time or 0 delay
        scheduled_at = _parse_dt(flight_record.get("scheduledAt"))
        estimated_at = _parse_dt(flight_record.get("estimatedAt"))
        actual_at = _parse_dt(flight_record.get("actualAt"))
        observed_at = _parse_dt(flight_record.get("observedAt") or data.get("observedAt"))
        raw_status = str(flight_record.get("status", "UNKNOWN")).upper()
        landed_only = raw_status == "LANDED"
        if landed_only:
            status = ArrivalStatus.ARRIVED
        elif flight_record.get("divertedTo"):
            status = ArrivalStatus.DIVERTED
        else:
            status = ArrivalStatus(raw_status)
        operating_service = str(flight_record.get("operatingService", query.service_number))
        aliases = tuple(str(a) for a in flight_record.get("codeshareAliases", []))
        source = str(flight_record.get("source", data.get("source", "LIVE_FLIGHT_API")))
        is_mock = bool(flight_record.get("isMock", data.get("isMock", False)))
        # Landing NEVER establishes baggage collection or guest readiness
        baggage_ready = bool(flight_record.get("baggageClaimReady", False))
    except (KeyError, ValueError, TypeError) as exc:
        return FetchResult(
            ok=False,
            fault=TypedFault(
                kind=FaultKind.SCHEMA_DRIFT,
                provider="FLIGHT_ADAPTER",
                message=f"Flight payload schema error: {exc}",
                retryable=False,
            ),
        )

    obs = ArrivalObservation(
        arrival_id=query.arrival_id,
        mode=Mode.FLIGHT,
        source=source,
        service_number=operating_service,
        service_date=str(flight_record.get("serviceDate", query.service_date)),
        destination=str(flight_record.get("destination", query.destination)).upper(),
        scheduled_at=scheduled_at,
        estimated_at=estimated_at,
        actual_at=actual_at,
        status=status,
        observed_at=observed_at,
        received_at=now,
        sequence=flight_record.get("sequence", data.get("sequence")),
        terminal_or_platform=flight_record.get("terminal"),
        operating_service=operating_service,
        codeshare_aliases=aliases,
        baggage_ready=baggage_ready,
        is_mock=is_mock,
        raw_provenance={
            "divertedTo": flight_record.get("divertedTo"),
            "terminalChanged": bool(flight_record.get("terminalChanged", False)),
            "landedOnly": landed_only,
        },
    )
    res = FetchResult(ok=True, observation=obs)
    if deduplicator:
        deduplicator.put(query, now, res)
    if polling_tracker:
        polling_tracker.record(query, obs)
    return res


@dataclass
class MockHttpClient:
    """Explicitly synthetic HTTP double for local fixtures and tests."""

    responses: list[HttpResponse | Exception]

    def get(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        timeout_s: float = 3.0,
    ) -> HttpResponse:
        if not self.responses:
            return HttpResponse(status_code=404, body={"error": "No mock response queued"})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
