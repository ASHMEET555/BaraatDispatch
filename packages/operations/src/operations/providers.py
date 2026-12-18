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

    def _key(self, query: ArrivalQuery) -> tuple[str, str, str, str]:
        svc = (query.operating_carrier or "") + query.service_number
        return (query.mode.value, svc.upper(), query.service_date, query.destination.upper())

    def get(self, query: ArrivalQuery, now: datetime) -> FetchResult | None:
        k = self._key(query)
        entry = self._cache.get(k)
        if entry is None:
            return None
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
        if result.ok:
            self._cache[self._key(query)] = (now, result)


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
    clock: Clock | None = None,
) -> FetchResult:
    """Fetch and map a train arrival observation or typed fault."""
    clk = clock or SystemClock()
    now = clk.now()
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
            stop_record = matched[0]

        scheduled_at = _parse_dt(stop_record["scheduledAt"])
        if scheduled_at is None:
            raise ValueError("Missing scheduledAt")
        estimated_at = _parse_dt(stop_record.get("estimatedAt"))
        actual_at = _parse_dt(stop_record.get("actualAt"))
        observed_at = _parse_dt(data.get("observedAt")) or now
        status = ArrivalStatus(str(stop_record.get("status", data.get("status", "UNKNOWN"))))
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
        raw_provenance={"overnight": bool(data.get("overnight", False))},
    )
    res = FetchResult(ok=True, observation=obs)
    if deduplicator:
        deduplicator.put(query, now, res)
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
    clock: Clock | None = None,
) -> FetchResult:
    """Fetch and map a flight arrival observation or typed fault."""
    clk = clock or SystemClock()
    now = clk.now()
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
        scheduled_at = _parse_dt(data["scheduledAt"])
        if scheduled_at is None:
            raise ValueError("Missing scheduledAt")
        estimated_at = _parse_dt(data.get("estimatedAt"))
        actual_at = _parse_dt(data.get("actualAt"))
        observed_at = _parse_dt(data.get("observedAt")) or now
        status = ArrivalStatus(str(data.get("status", "UNKNOWN")))
        operating_service = str(data.get("operatingService", query.service_number))
        aliases = tuple(str(a) for a in data.get("codeshareAliases", []))
        source = str(data.get("source", "LIVE_FLIGHT_API"))
        is_mock = bool(data.get("isMock", False))
        # Landing does NOT establish baggage collection or readiness
        baggage_ready = bool(data.get("baggageClaimReady", False))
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
        service_date=str(data.get("serviceDate", query.service_date)),
        destination=str(data.get("destination", query.destination)).upper(),
        scheduled_at=scheduled_at,
        estimated_at=estimated_at,
        actual_at=actual_at,
        status=status,
        observed_at=observed_at,
        received_at=now,
        sequence=data.get("sequence"),
        terminal_or_platform=data.get("terminal"),
        operating_service=operating_service,
        codeshare_aliases=aliases,
        baggage_ready=baggage_ready,
        is_mock=is_mock,
        raw_provenance={
            "divertedTo": data.get("divertedTo"),
            "terminalChanged": bool(data.get("terminalChanged", False)),
        },
    )
    res = FetchResult(ok=True, observation=obs)
    if deduplicator:
        deduplicator.put(query, now, res)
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
