"""Train and flight provider adapters with bounded retries, circuit breakers, and mock fixtures."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import random
import time
from typing import Any, Callable, Mapping
import urllib.parse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .http_client import (
    HttpClient,
    HttpNetworkError,
    HttpResponse,
    HttpTimeoutError,
    extract_rate_limit_headers,
    parse_retry_after,
    redact_secrets,
)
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
            ref = obs.observed_at or obs.received_at
            if _is_future_timestamp(obs.actual_at, ref, skew_min=2):
                return False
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


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _is_future_timestamp(ts: datetime, ref: datetime, skew_min: int = 2) -> bool:
    return _ensure_aware(ts) > _ensure_aware(ref) + timedelta(minutes=skew_min)


def inspect_json_schema(obj: Any, prefix: str = "", max_depth: int = 5) -> dict[str, str]:
    """Return redacted JSON key paths and Python value types (no values or PII)."""
    result: dict[str, str] = {}
    if max_depth <= 0:
        if prefix:
            result[prefix] = type(obj).__name__
        return result
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_path = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (dict, list)):
                result.update(inspect_json_schema(v, key_path, max_depth=max_depth - 1))
            else:
                result[key_path] = "null" if v is None else type(v).__name__
    elif isinstance(obj, list):
        arr_path = f"{prefix}[]" if prefix else "[]"
        if not obj:
            result[arr_path] = "empty_list"
        else:
            result.update(inspect_json_schema(obj[0], arr_path, max_depth=max_depth - 1))
    elif prefix:
        result[prefix] = "null" if obj is None else type(obj).__name__
    return result


_ZONE_FALLBACK_OFFSETS: dict[str, timezone] = {
    "ASIA/KOLKATA": timezone(timedelta(hours=5, minutes=30)),
    "ASIA/CALCUTTA": timezone(timedelta(hours=5, minutes=30)),
    "ASIA/DUBAI": timezone(timedelta(hours=4)),
    "ASIA/SINGAPORE": timezone(timedelta(hours=8)),
    "ASIA/BANGKOK": timezone(timedelta(hours=7)),
    "EUROPE/LONDON": timezone.utc,
    "UTC": timezone.utc,
    "AMERICA/NEW_YORK": timezone(timedelta(hours=-5)),
    "AMERICA/CHICAGO": timezone(timedelta(hours=-6)),
    "AMERICA/LOS_ANGELES": timezone(timedelta(hours=-8)),
}


def _resolve_tz(tz_name: str | None) -> Any:
    if not tz_name or not str(tz_name).strip():
        return None
    name = str(tz_name).strip()
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, Exception):
        return _ZONE_FALLBACK_OFFSETS.get(name.upper())


def _normalize_aviationstack_dt(raw: Any, tz_name: str | None) -> tuple[datetime | None, bool]:
    """Attach airport local offset when Aviationstack stamps local wall-clock time with +00:00."""
    dt = _parse_dt(raw)
    if dt is None or not tz_name:
        return dt, False
    is_placeholder_utc = (
        dt.tzinfo is None
        or dt.utcoffset() == timedelta(0)
        or (isinstance(raw, str) and (raw.endswith("+00:00") or raw.endswith("Z")))
    )
    if not is_placeholder_utc:
        return dt, False
    target_tz = _resolve_tz(tz_name)
    if target_tz is None:
        return dt, False
    # Replace tzinfo without shifting wall-clock hour/minute
    naive = dt.replace(tzinfo=None)
    if isinstance(target_tz, ZoneInfo):
        return naive.replace(tzinfo=target_tz), True
    return naive.replace(tzinfo=target_tz), True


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


def _parse_retry_after(headers: Mapping[str, str], now: datetime | None = None) -> int | None:
    for k, v in headers.items():
        if k.lower() == "retry-after":
            return parse_retry_after(v, now=now)
    return None


def _normalize_iata(code: str) -> str:
    return code.replace("-", "").strip().upper()


def _map_json_error(
    data: dict[str, Any],
    *,
    status_code: int,
    provider_name: str,
    rl_headers: dict[str, str],
    now: datetime,
) -> TypedFault | None:
    err = data.get("error")
    if not isinstance(err, dict):
        return None
    err_code = str(err.get("code", "")).strip()
    err_msg = redact_secrets(str(err.get("message", "Provider error")))
    lc = err_code.lower()
    uc = err_code.upper()

    if lc in ("invalid_access_key", "unauthorized", "invalid_token") or status_code == 401:
        return TypedFault(
            kind=FaultKind.INVALID_CREDENTIALS,
            provider=provider_name,
            message=err_msg or "Provider rejected credentials.",
            status_code=status_code,
            retryable=False,
            rate_limit_headers=rl_headers,
        )
    if lc in ("https_access_restricted", "function_access_restricted"):
        return TypedFault(
            kind=FaultKind.CONFIG_OR_PLAN_RESTRICTED,
            provider=provider_name,
            message=err_msg or f"Plan or protocol restriction ({err_code}).",
            status_code=status_code,
            retryable=False,
            rate_limit_headers=rl_headers,
        )
    if lc in ("rate_limit_reached", "usage_limit_reached", "daily_usage_limit_reached"):
        return TypedFault(
            kind=FaultKind.RATE_LIMIT,
            provider=provider_name,
            message=err_msg or f"Provider rate/usage limit reached ({err_code}).",
            status_code=status_code,
            retryable=True,
            retry_after_seconds=_parse_retry_after(rl_headers, now=now),
            rate_limit_headers=rl_headers,
        )
    if lc == "validation_error":
        ctx = err.get("context")
        ctx_fields = ",".join(sorted(str(k) for k in ctx.keys())) if isinstance(ctx, dict) else ""
        detail = f"validation_error ({ctx_fields})" if ctx_fields else "validation_error"
        return TypedFault(
            kind=FaultKind.SCHEMA_DRIFT,
            provider=provider_name,
            message=redact_secrets(f"{detail}: {err_msg}") if err_msg else detail,
            status_code=status_code,
            retryable=False,
            rate_limit_headers=rl_headers,
        )
    if uc == "TRAIN_NOT_RUNNING":
        return TypedFault(
            kind=FaultKind.TRAIN_NOT_RUNNING,
            provider=provider_name,
            message=err_msg or "Train is not running on requested date.",
            status_code=status_code,
            retryable=False,
            rate_limit_headers=rl_headers,
        )
    if uc in ("TRAIN_NOT_FOUND", "HISTORICAL_NOT_INCLUDED"):
        return TypedFault(
            kind=FaultKind.NO_RESULT,
            provider=provider_name,
            message=err_msg or f"No result ({err_code}).",
            status_code=status_code,
            retryable=False,
            rate_limit_headers=rl_headers,
        )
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
) -> tuple[dict[str, Any] | None, dict[str, str], TypedFault | None]:
    now = clock.now()
    if circuit_breaker and circuit_breaker.is_open(now):
        return (
            None,
            {},
            TypedFault(
                kind=FaultKind.CIRCUIT_OPEN,
                provider=provider_name,
                message="Circuit breaker open; skipping live call.",
                retryable=True,
            ),
        )

    last_fault: TypedFault | None = None
    last_headers: dict[str, str] = {}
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
                message=redact_secrets(f"Request timed out: {exc}"),
                retryable=True,
            )
        except (ConnectionError, OSError, HttpNetworkError) as exc:
            last_fault = TypedFault(
                kind=FaultKind.NETWORK_FAILURE,
                provider=provider_name,
                message=redact_secrets(f"Network error: {exc}"),
                retryable=True,
            )
        else:
            code = resp.status_code
            rl_headers = extract_rate_limit_headers(resp.headers)
            last_headers = rl_headers

            parsed_err_body: dict[str, Any] | None = None
            try:
                parsed_err_body = _parse_json(resp.body)
            except (ValueError, json.JSONDecodeError):
                parsed_err_body = None

            if code == 401:
                if circuit_breaker:
                    circuit_breaker.record_failure(clock.now())
                mapped = (
                    _map_json_error(
                        parsed_err_body,
                        status_code=code,
                        provider_name=provider_name,
                        rl_headers=rl_headers,
                        now=clock.now(),
                    )
                    if parsed_err_body
                    else None
                )
                return (
                    None,
                    rl_headers,
                    mapped
                    or TypedFault(
                        kind=FaultKind.INVALID_CREDENTIALS,
                        provider=provider_name,
                        message="Provider rejected credentials.",
                        status_code=code,
                        retryable=False,
                        rate_limit_headers=rl_headers,
                    ),
                )

            if code == 403:
                if circuit_breaker:
                    circuit_breaker.record_failure(clock.now())
                mapped = (
                    _map_json_error(
                        parsed_err_body,
                        status_code=code,
                        provider_name=provider_name,
                        rl_headers=rl_headers,
                        now=clock.now(),
                    )
                    if parsed_err_body
                    else None
                )
                return (
                    None,
                    rl_headers,
                    mapped
                    or TypedFault(
                        kind=FaultKind.FORBIDDEN,
                        provider=provider_name,
                        message="Provider denied access (403).",
                        status_code=code,
                        retryable=False,
                        rate_limit_headers=rl_headers,
                    ),
                )

            if code in (404, 422):
                if circuit_breaker:
                    circuit_breaker.record_success()
                mapped = (
                    _map_json_error(
                        parsed_err_body,
                        status_code=code,
                        provider_name=provider_name,
                        rl_headers=rl_headers,
                        now=clock.now(),
                    )
                    if parsed_err_body
                    else None
                )
                return (
                    None,
                    rl_headers,
                    mapped
                    or TypedFault(
                        kind=FaultKind.NO_RESULT,
                        provider=provider_name,
                        message="Service or stop not found.",
                        status_code=code,
                        retryable=False,
                        rate_limit_headers=rl_headers,
                    ),
                )

            if code == 429:
                retry_after = _parse_retry_after(resp.headers, now=clock.now())
                last_fault = TypedFault(
                    kind=FaultKind.RATE_LIMIT,
                    provider=provider_name,
                    message="Provider rate limit exceeded.",
                    status_code=code,
                    retryable=True,
                    retry_after_seconds=retry_after,
                    rate_limit_headers=rl_headers,
                )
            elif 500 <= code < 600:
                last_fault = TypedFault(
                    kind=FaultKind.SERVER_ERROR,
                    provider=provider_name,
                    message=f"Provider returned {code}.",
                    status_code=code,
                    retryable=True,
                    rate_limit_headers=rl_headers,
                )
            elif 200 <= code < 300:
                if parsed_err_body is None:
                    if circuit_breaker:
                        circuit_breaker.record_failure(clock.now())
                    return (
                        None,
                        rl_headers,
                        TypedFault(
                            kind=FaultKind.SCHEMA_DRIFT,
                            provider=provider_name,
                            message="Malformed JSON payload.",
                            status_code=code,
                            retryable=False,
                            rate_limit_headers=rl_headers,
                        ),
                    )
                mapped_200 = _map_json_error(
                    parsed_err_body,
                    status_code=code,
                    provider_name=provider_name,
                    rl_headers=rl_headers,
                    now=clock.now(),
                )
                if mapped_200 is not None:
                    if mapped_200.kind in (FaultKind.INVALID_CREDENTIALS, FaultKind.CONFIG_OR_PLAN_RESTRICTED):
                        if circuit_breaker:
                            circuit_breaker.record_failure(clock.now())
                    return None, rl_headers, mapped_200
                if circuit_breaker:
                    circuit_breaker.record_success()
                return parsed_err_body, rl_headers, None
            else:
                return (
                    None,
                    rl_headers,
                    TypedFault(
                        kind=FaultKind.SCHEMA_DRIFT,
                        provider=provider_name,
                        message=f"Unexpected HTTP status {code}.",
                        status_code=code,
                        retryable=False,
                        rate_limit_headers=rl_headers,
                    ),
                )

        if attempt < retry_policy.max_attempts and last_fault and last_fault.retryable:
            delay = retry_policy.compute_delay(attempt, last_fault.retry_after_seconds)
            if delay > 0:
                retry_policy.sleep_fn(delay)

    if circuit_breaker and last_fault:
        circuit_breaker.record_failure(clock.now())
    return None, last_headers, last_fault


def _map_railradar_status(raw_status: Any, *, skipped: bool = False) -> ArrivalStatus:
    if skipped:
        return ArrivalStatus.SKIPPED_STOP
    s = str(raw_status or "UNKNOWN").strip().upper()
    mapping = {
        "ON_TIME": ArrivalStatus.ON_TIME,
        "ONTIME": ArrivalStatus.ON_TIME,
        "RIGHT_TIME": ArrivalStatus.ON_TIME,
        "RUNNING": ArrivalStatus.ON_TIME,
        "IN_TRANSIT": ArrivalStatus.ON_TIME,
        "EN_ROUTE": ArrivalStatus.ON_TIME,
        "ACTIVE": ArrivalStatus.ON_TIME,
        "ON_TRACK": ArrivalStatus.ON_TIME,
        "DEPARTED": ArrivalStatus.ON_TIME,
        "STARTED": ArrivalStatus.ON_TIME,
        "DELAYED": ArrivalStatus.DELAYED,
        "LATE": ArrivalStatus.DELAYED,
        "ARRIVED": ArrivalStatus.ARRIVED,
        "REACHED": ArrivalStatus.ARRIVED,
        "CANCELLED": ArrivalStatus.CANCELLED,
        "PARTIAL_CANCELLED": ArrivalStatus.CANCELLED,
        "PARTIALLY_CANCELLED": ArrivalStatus.CANCELLED,
        "PARTIAL_SOURCE": ArrivalStatus.CANCELLED,
        "PARTIAL_DESTINATION": ArrivalStatus.CANCELLED,
        "DIVERTED": ArrivalStatus.DIVERTED,
        "RESCHEDULED": ArrivalStatus.RESCHEDULED,
        "SKIPPED": ArrivalStatus.SKIPPED_STOP,
        "SKIPPED_STOP": ArrivalStatus.SKIPPED_STOP,
        "SCHEDULED": ArrivalStatus.SCHEDULED,
        "NOT_STARTED": ArrivalStatus.SCHEDULED,
        "YET_TO_START": ArrivalStatus.SCHEDULED,
        "UPCOMING": ArrivalStatus.SCHEDULED,
    }
    return mapping.get(s, ArrivalStatus.UNKNOWN)


def _extract_railradar_exception_status(exceptions: Any) -> tuple[ArrivalStatus | None, list[dict[str, Any]]]:
    if not exceptions:
        return None, []
    items = [exceptions] if isinstance(exceptions, dict) else (exceptions if isinstance(exceptions, list) else [])
    sanitized: list[dict[str, Any]] = []
    exc_status: ArrivalStatus | None = None
    for item in items:
        entry = item if isinstance(item, dict) else {"type": str(item)}
        raw_type = str(entry.get("type", entry.get("status", entry.get("code", "")))).upper()
        sanitized.append(
            {
                "type": raw_type or "UNKNOWN",
                "reason": redact_secrets(str(entry.get("reason", entry.get("message", ""))))[:120],
            }
        )
        if exc_status is None:
            if "CANCEL" in raw_type or raw_type in ("PARTIAL_SOURCE", "PARTIAL_DESTINATION"):
                exc_status = ArrivalStatus.CANCELLED
            elif "DIVERT" in raw_type:
                exc_status = ArrivalStatus.DIVERTED
            elif "RESCHED" in raw_type:
                exc_status = ArrivalStatus.RESCHEDULED
            elif "SKIP" in raw_type:
                exc_status = ArrivalStatus.SKIPPED_STOP
    return exc_status, sanitized


def _parse_railradar_payload(
    data: dict[str, Any],
    query: ArrivalQuery,
    now: datetime,
    rl_headers: dict[str, str],
) -> FetchResult:
    if data.get("success") is False:
        err = data.get("error") if isinstance(data.get("error"), dict) else {}
        code_str = str(err.get("code", "")).upper()
        msg = redact_secrets(str(err.get("message", "RailRadar returned an error.")))
        kind = (
            FaultKind.TRAIN_NOT_RUNNING
            if code_str == "TRAIN_NOT_RUNNING"
            else FaultKind.NO_RESULT
            if code_str in ("TRAIN_NOT_FOUND", "HISTORICAL_NOT_INCLUDED")
            else FaultKind.SCHEMA_DRIFT
        )
        return FetchResult(
            ok=False,
            fault=TypedFault(
                kind=kind,
                provider="TRAIN_ADAPTER",
                message=msg,
                retryable=False,
                rate_limit_headers=rl_headers,
            ),
            rate_limit_headers=rl_headers,
            top_level_keys=tuple(data.keys()),
        )

    inner = data.get("data") if isinstance(data.get("data"), dict) else data
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    resp_train = inner.get("trainNumber") or inner.get("train_number")
    if resp_train is not None and str(resp_train) != query.service_number:
        return FetchResult(
            ok=False,
            fault=TypedFault(
                kind=FaultKind.NO_RESULT,
                provider="TRAIN_ADAPTER",
                message=f"Mismatched train number {resp_train} for query {query.service_number}.",
                retryable=False,
                rate_limit_headers=rl_headers,
            ),
            rate_limit_headers=rl_headers,
            top_level_keys=tuple(data.keys()),
        )

    resp_date = (
        inner.get("originServiceDate")
        or inner.get("journeyDate")
        or inner.get("startDate")
    )
    if resp_date is not None and str(resp_date) != query.service_date:
        return FetchResult(
            ok=False,
            fault=TypedFault(
                kind=FaultKind.NO_RESULT,
                provider="TRAIN_ADAPTER",
                message=f"Mismatched origin service date {resp_date} for query {query.service_date}.",
                retryable=False,
                rate_limit_headers=rl_headers,
            ),
            rate_limit_headers=rl_headers,
            top_level_keys=tuple(data.get("data", data).keys()) if "data" in data else tuple(data.keys()),
        )

    stops = inner.get("stops")
    if not isinstance(stops, list):
        stops = inner.get("route")
    stop_record: dict[str, Any] = inner
    if isinstance(stops, list):
        matched = []
        for s in stops:
            if not isinstance(s, dict):
                continue
            code = str(s.get("stationCode") or s.get("station_code") or "").upper()
            seq = s.get("stopSequence", s.get("stop_number", s.get("sequence")))
            if code == query.destination.upper() and (
                query.stop_sequence is None or seq == query.stop_sequence
            ):
                matched.append(s)
        if not matched:
            return FetchResult(
                ok=False,
                fault=TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider="TRAIN_ADAPTER",
                    message=f"Destination stop {query.destination} not found in train route.",
                    retryable=False,
                    rate_limit_headers=rl_headers,
                ),
                rate_limit_headers=rl_headers,
                top_level_keys=tuple(data.keys()),
            )
        if len(matched) > 1 and query.stop_sequence is None:
            return FetchResult(
                ok=False,
                fault=TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider="TRAIN_ADAPTER",
                    message=f"Multiple stops match {query.destination}; stop_sequence is required.",
                    retryable=False,
                    rate_limit_headers=rl_headers,
                ),
                rate_limit_headers=rl_headers,
                top_level_keys=tuple(data.keys()),
            )
        stop_record = matched[0]
    else:
        single_code = inner.get("stationCode") or inner.get("station_code")
        if single_code is not None and str(single_code).upper() != query.destination.upper():
            return FetchResult(
                ok=False,
                fault=TypedFault(
                    kind=FaultKind.NO_RESULT,
                    provider="TRAIN_ADAPTER",
                    message=f"Destination stop {query.destination} did not match response.",
                    retryable=False,
                    rate_limit_headers=rl_headers,
                ),
                rate_limit_headers=rl_headers,
                top_level_keys=tuple(data.keys()),
            )

    exceptions = inner.get("exceptions")
    exc_status, sanitized_exceptions = _extract_railradar_exception_status(exceptions)

    scheduled_at = _parse_dt(
        stop_record.get("scheduledAt")
        or stop_record.get("scheduledArrival")
        or stop_record.get("sta")
    )
    estimated_at = _parse_dt(
        stop_record.get("estimatedAt")
        or stop_record.get("estimatedArrival")
        or stop_record.get("eta")
    )
    actual_at = _parse_dt(
        stop_record.get("actualAt")
        or stop_record.get("actualArrival")
        or stop_record.get("ata")
    )
    observed_at = _parse_dt(
        inner.get("observedAt")
        or inner.get("lastUpdatedAt")
        or inner.get("updatedAt")
        or meta.get("observedAt")
        or meta.get("timestamp")
    )

    # Guard against future arrival timestamps erroneously returned in actualAt/actualArrival
    ref_now = observed_at or now
    explicit_arrived_flag = stop_record.get(
        "arrived", stop_record.get("hasArrived", stop_record.get("isReached"))
    )
    if actual_at is not None and (
        _is_future_timestamp(actual_at, ref_now, skew_min=2)
        or explicit_arrived_flag is False
    ):
        if estimated_at is None:
            estimated_at = actual_at
        actual_at = None

    skipped = bool(stop_record.get("skipped", False))
    raw_status_candidate = (
        stop_record.get("status")
        or stop_record.get("liveStatus")
        or inner.get("status")
        or inner.get("currentStatus")
        or inner.get("liveStatus")
        or inner.get("runningStatus")
        or inner.get("state")
    )
    status = exc_status or _map_railradar_status(raw_status_candidate, skipped=skipped)

    # Derive active train status from delay / location / reached flags when status is missing/UNKNOWN
    delay_val = stop_record.get(
        "delayMinutes",
        stop_record.get("delay", inner.get("delayMinutes", inner.get("delay"))),
    )
    delay_min: float | None = None
    if isinstance(delay_val, (int, float)):
        delay_min = float(delay_val)
    elif scheduled_at is not None and (actual_at or estimated_at) is not None:
        eff = actual_at or estimated_at
        if eff is not None:
            delay_min = (_ensure_aware(eff) - _ensure_aware(scheduled_at)).total_seconds() / 60.0

    loc = inner.get("currentLocation")
    safe_loc: dict[str, Any] | None = None
    if isinstance(loc, dict):
        safe_loc = {
            k: loc[k]
            for k in ("segmentProgress", "speedKmh", "bearingDegrees")
            if k in loc and isinstance(loc[k], (int, float))
        }

    if status == ArrivalStatus.UNKNOWN:
        if actual_at is not None and (
            explicit_arrived_flag is True or not _is_future_timestamp(actual_at, ref_now, skew_min=2)
        ):
            status = ArrivalStatus.ARRIVED
        elif delay_min is not None and delay_min > 0:
            status = ArrivalStatus.DELAYED
        elif safe_loc or estimated_at is not None:
            status = ArrivalStatus.ON_TIME
    elif (
        status in (ArrivalStatus.SCHEDULED, ArrivalStatus.ON_TIME)
        and actual_at is None
        and estimated_at is not None
        and scheduled_at is not None
        and (_ensure_aware(estimated_at) - _ensure_aware(scheduled_at)).total_seconds() / 60.0 > 5.0
    ):
        status = ArrivalStatus.DELAYED
    elif status == ArrivalStatus.ON_TIME and delay_min is not None and delay_min > 0:
        status = ArrivalStatus.DELAYED

    is_mock = bool(data.get("isMock", inner.get("isMock", False)))
    source = str(
        data.get("source")
        or inner.get("source")
        or ("MOCK_TRAIN_API" if is_mock else "RAILRADAR")
    )
    stop_seq = stop_record.get(
        "stopSequence", stop_record.get("stop_number", stop_record.get("sequence"))
    )

    obs = ArrivalObservation(
        arrival_id=query.arrival_id,
        mode=Mode.TRAIN,
        source=source,
        service_number=str(resp_train or query.service_number),
        service_date=str(resp_date or query.service_date),
        destination=query.destination.upper(),
        scheduled_at=scheduled_at,
        estimated_at=estimated_at,
        actual_at=actual_at,
        status=status,
        observed_at=observed_at,
        received_at=now,
        sequence=data.get("sequence", inner.get("sequence")),
        terminal_or_platform=stop_record.get("platform"),
        is_mock=is_mock,
        raw_provenance={
            "overnight": bool(inner.get("overnight", False)),
            "stopSequence": stop_seq,
            "providerStatus": str(raw_status_candidate) if raw_status_candidate is not None else None,
            "exceptions": sanitized_exceptions,
            "currentLocation": safe_loc,
        },
    )
    return FetchResult(
        ok=True,
        observation=obs,
        rate_limit_headers=rl_headers,
        top_level_keys=tuple(data.keys()),
        schema_shape=inspect_json_schema(data),
    )


def _map_aviationstack_status(raw_status: Any) -> tuple[ArrivalStatus, bool]:
    s = str(raw_status or "UNKNOWN").strip().lower()
    if s == "landed":
        return ArrivalStatus.ARRIVED, True
    mapping = {
        "scheduled": ArrivalStatus.SCHEDULED,
        "active": ArrivalStatus.IN_FLIGHT,
        "en-route": ArrivalStatus.IN_FLIGHT,
        "on_time": ArrivalStatus.ON_TIME,
        "delayed": ArrivalStatus.DELAYED,
        "arrived": ArrivalStatus.ARRIVED,
        "cancelled": ArrivalStatus.CANCELLED,
        "diverted": ArrivalStatus.DIVERTED,
        "rescheduled": ArrivalStatus.RESCHEDULED,
        "incident": ArrivalStatus.INCIDENT,
    }
    return mapping.get(s, ArrivalStatus.UNKNOWN), False


def _parse_aviationstack_payload(
    data: dict[str, Any],
    query: ArrivalQuery,
    now: datetime,
    rl_headers: dict[str, str],
    *,
    match_first: bool = False,
) -> FetchResult:
    rows = data.get("data")
    if not isinstance(rows, list):
        raise ValueError("Missing data[] in Aviationstack payload")

    q_svc = _normalize_iata(query.service_number)
    discovery = match_first or q_svc in ("", "*", "ANY")
    matched: list[tuple[int, dict[str, Any]]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        arrival = row.get("arrival") if isinstance(row.get("arrival"), dict) else {}
        flight = row.get("flight") if isinstance(row.get("flight"), dict) else {}
        arr_iata = str(arrival.get("iata") or "").upper()
        if arr_iata and arr_iata != query.destination.upper():
            continue
        row_date = row.get("flight_date")
        if not discovery and row_date and str(row_date) != query.service_date:
            continue
        flight_iata = _normalize_iata(str(flight.get("iata") or ""))
        flight_num = _normalize_iata(str(flight.get("number") or ""))
        codeshared = flight.get("codeshared") if isinstance(flight.get("codeshared"), dict) else {}
        cs_iata = _normalize_iata(str(codeshared.get("flight_iata") or ""))
        if discovery or q_svc in (flight_iata, flight_num, cs_iata) or not (flight_iata or flight_num):
            score = 0
            if arr_iata == query.destination.upper():
                score += 4
            if row_date and str(row_date) == query.service_date:
                score += 4
            if not discovery and (flight_iata == q_svc or cs_iata == q_svc):
                score += 2
            if not codeshared:
                score += 1
            matched.append((score, row))

    if not matched:
        return FetchResult(
            ok=False,
            fault=TypedFault(
                kind=FaultKind.NO_RESULT,
                provider="FLIGHT_ADAPTER",
                message=f"No Aviationstack row matching {query.service_number} at {query.destination} on {query.service_date}.",
                retryable=False,
                rate_limit_headers=rl_headers,
            ),
            rate_limit_headers=rl_headers,
            top_level_keys=tuple(data.keys()),
            schema_shape=inspect_json_schema(data),
        )

    matched.sort(key=lambda item: item[0], reverse=True)
    row = matched[0][1]
    arrival = row.get("arrival") if isinstance(row.get("arrival"), dict) else {}
    flight = row.get("flight") if isinstance(row.get("flight"), dict) else {}
    codeshared = flight.get("codeshared") if isinstance(flight.get("codeshared"), dict) else {}

    marketed_iata = str(flight.get("iata") or query.service_number).upper()
    cs_airline = str(codeshared.get("airline_iata") or "").strip().upper()
    cs_number = str(codeshared.get("flight_number") or "").strip().upper()
    cs_flight_iata = str(codeshared.get("flight_iata") or "").strip().upper()
    cs_combined = f"{cs_airline}{cs_number}" if (cs_airline and cs_number) else ""
    if codeshared and (cs_flight_iata or cs_combined):
        operating_service = cs_flight_iata or cs_combined
        aliases = (marketed_iata,) if marketed_iata and marketed_iata != operating_service else ()
    else:
        operating_service = marketed_iata
        aliases = ()

    arrival_tz = str(arrival.get("timezone") or "").strip() or None
    scheduled_at, sched_norm = _normalize_aviationstack_dt(arrival.get("scheduled"), arrival_tz)
    estimated_at, est_norm = _normalize_aviationstack_dt(arrival.get("estimated"), arrival_tz)
    actual_at, act_norm = _normalize_aviationstack_dt(arrival.get("actual"), arrival_tz)
    # live.updated from Aviationstack is true UTC; never re-tag it with airport local tz
    live_info = row.get("live") if isinstance(row.get("live"), dict) else {}
    observed_at = _parse_dt(
        live_info.get("updated") or row.get("observed_at") or arrival.get("observed_at")
    )
    status, landed_only = _map_aviationstack_status(row.get("flight_status"))
    is_mock = bool(data.get("isMock", row.get("isMock", False)))
    source = str(data.get("source") or ("MOCK_FLIGHT_API" if is_mock else "AVIATIONSTACK"))

    provenance: dict[str, Any] = {
        "gate": arrival.get("gate"),
        "delay": arrival.get("delay"),
        "landedOnly": landed_only,
        "codeshared": bool(codeshared),
    }
    if arrival_tz:
        provenance["arrivalTimezone"] = arrival_tz
    if sched_norm or est_norm or act_norm:
        provenance["timezoneNormalizedFrom"] = "arrival.timezone"

    obs = ArrivalObservation(
        arrival_id=query.arrival_id,
        mode=Mode.FLIGHT,
        source=source,
        service_number=operating_service,
        service_date=str(row.get("flight_date") or query.service_date),
        destination=str(arrival.get("iata") or query.destination).upper(),
        scheduled_at=scheduled_at,
        estimated_at=estimated_at,
        actual_at=actual_at,
        status=status,
        observed_at=observed_at,
        received_at=now,
        terminal_or_platform=arrival.get("terminal"),
        operating_service=operating_service,
        codeshare_aliases=aliases,
        baggage_ready=False,  # Aviationstack landing never establishes baggage readiness
        is_mock=is_mock,
        raw_provenance=provenance,
    )
    return FetchResult(
        ok=True,
        observation=obs,
        rate_limit_headers=rl_headers,
        top_level_keys=tuple(data.keys()),
        schema_shape=inspect_json_schema(data),
    )


def fetch_train(
    query: ArrivalQuery,
    client: HttpClient,
    *,
    base_url: str = "https://api.railradar.in",
    api_key: str | None = None,
    headers: Mapping[str, str] | None = None,
    retry_policy: RetryPolicy | None = None,
    circuit_breaker: CircuitBreaker | None = None,
    deduplicator: QueryDeduplicator | None = None,
    polling_tracker: PollingTracker | None = None,
    clock: Clock | None = None,
) -> FetchResult:
    """Fetch and map a train arrival observation or typed fault (RailRadar + mock formats)."""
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
    req_headers = dict(headers) if headers else {}
    if api_key and "authorization" not in {k.lower() for k in req_headers}:
        req_headers["Authorization"] = f"Bearer {api_key}"

    params: dict[str, Any] = {
        "date": query.service_date,
        "haltsOnly": "true",
        "authoritative": "false",
    }
    if query.stop_sequence is not None:
        params["stopSequence"] = query.stop_sequence

    url = f"{base_url.rstrip('/')}/v1/trains/{urllib.parse.quote(query.service_number, safe='')}/live"
    data, rl_headers, fault = _execute_with_resilience(
        provider_name="TRAIN_ADAPTER",
        url=url,
        params=params,
        headers=req_headers or None,
        client=client,
        retry_policy=policy,
        circuit_breaker=circuit_breaker,
        clock=clk,
    )
    if fault is not None or data is None:
        return FetchResult(ok=False, fault=fault, rate_limit_headers=rl_headers)

    try:
        if "success" in data or isinstance(data.get("data"), dict):
            res = _parse_railradar_payload(data, query, now, rl_headers)
        else:
            resp_train = data.get("trainNumber")
            if resp_train is not None and str(resp_train) != query.service_number:
                return FetchResult(
                    ok=False,
                    fault=TypedFault(
                        kind=FaultKind.NO_RESULT,
                        provider="TRAIN_ADAPTER",
                        message=f"Mismatched train number {resp_train} for query {query.service_number}.",
                        retryable=False,
                        rate_limit_headers=rl_headers,
                    ),
                    rate_limit_headers=rl_headers,
                    top_level_keys=tuple(data.keys()),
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
                        rate_limit_headers=rl_headers,
                    ),
                    rate_limit_headers=rl_headers,
                    top_level_keys=tuple(data.keys()),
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
                            rate_limit_headers=rl_headers,
                        ),
                        rate_limit_headers=rl_headers,
                        top_level_keys=tuple(data.keys()),
                    )
                if len(matched) > 1 and query.stop_sequence is None:
                    return FetchResult(
                        ok=False,
                        fault=TypedFault(
                            kind=FaultKind.NO_RESULT,
                            provider="TRAIN_ADAPTER",
                            message=f"Multiple stops match {query.destination}; stop_sequence is required.",
                            retryable=False,
                            rate_limit_headers=rl_headers,
                        ),
                        rate_limit_headers=rl_headers,
                        top_level_keys=tuple(data.keys()),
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
                        rate_limit_headers=rl_headers,
                    ),
                    rate_limit_headers=rl_headers,
                    top_level_keys=tuple(data.keys()),
                )

            scheduled_at = _parse_dt(stop_record.get("scheduledAt"))
            estimated_at = _parse_dt(stop_record.get("estimatedAt"))
            actual_at = _parse_dt(stop_record.get("actualAt"))
            observed_at = _parse_dt(data.get("observedAt"))
            raw_status = str(stop_record.get("status", data.get("status", "UNKNOWN"))).upper()
            status = ArrivalStatus(raw_status)
            source = str(data.get("source", "LIVE_TRAIN_API"))
            is_mock = bool(data.get("isMock", False))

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
            res = FetchResult(
                ok=True,
                observation=obs,
                rate_limit_headers=rl_headers,
                top_level_keys=tuple(data.keys()),
            )
    except (KeyError, ValueError, TypeError) as exc:
        return FetchResult(
            ok=False,
            fault=TypedFault(
                kind=FaultKind.SCHEMA_DRIFT,
                provider="TRAIN_ADAPTER",
                message=redact_secrets(f"Train payload schema error: {exc}"),
                retryable=False,
                rate_limit_headers=rl_headers,
            ),
            rate_limit_headers=rl_headers,
            top_level_keys=tuple(data.keys()),
        )

    if res.ok and res.observation:
        if deduplicator:
            deduplicator.put(query, now, res)
        if polling_tracker:
            polling_tracker.record(query, res.observation)
    return res


def fetch_flight(
    query: ArrivalQuery,
    client: HttpClient,
    *,
    base_url: str = "https://api.aviationstack.com/v1",
    api_key: str | None = None,
    free_tier_mode: bool = True,
    limit: int | None = None,
    match_first: bool = False,
    headers: Mapping[str, str] | None = None,
    retry_policy: RetryPolicy | None = None,
    circuit_breaker: CircuitBreaker | None = None,
    deduplicator: QueryDeduplicator | None = None,
    polling_tracker: PollingTracker | None = None,
    clock: Clock | None = None,
) -> FetchResult:
    """Fetch and map a flight arrival observation or typed fault (Aviationstack + mock formats)."""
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
    clean_svc = _normalize_iata(query.service_number)
    discovery = match_first or clean_svc in ("", "*", "ANY")
    params: dict[str, Any] = {
        "arr_iata": query.destination.upper(),
    }
    if not discovery:
        if clean_svc.isdigit():
            params["flight_number"] = clean_svc
        else:
            params["flight_iata"] = clean_svc
    if limit is not None:
        params["limit"] = limit
    if api_key:
        params["access_key"] = api_key
    if not free_tier_mode:
        params["flight_date"] = query.service_date

    data, rl_headers, fault = _execute_with_resilience(
        provider_name="FLIGHT_ADAPTER",
        url=f"{base_url.rstrip('/')}/flights",
        params=params,
        headers=headers,
        client=client,
        retry_policy=policy,
        circuit_breaker=circuit_breaker,
        clock=clk,
    )
    if fault is not None or data is None:
        return FetchResult(ok=False, fault=fault, rate_limit_headers=rl_headers)

    try:
        if isinstance(data.get("data"), list):
            res = _parse_aviationstack_payload(
                data,
                query,
                now,
                rl_headers,
                match_first=discovery,
            )
        else:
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
                            rate_limit_headers=rl_headers,
                        ),
                        rate_limit_headers=rl_headers,
                        top_level_keys=tuple(data.keys()),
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
                        rate_limit_headers=rl_headers,
                    ),
                    rate_limit_headers=rl_headers,
                    top_level_keys=tuple(data.keys()),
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
                        rate_limit_headers=rl_headers,
                    ),
                    rate_limit_headers=rl_headers,
                    top_level_keys=tuple(data.keys()),
                )

            scheduled_at = _parse_dt(flight_record.get("scheduledAt"))
            estimated_at = _parse_dt(flight_record.get("estimatedAt"))
            actual_at = _parse_dt(flight_record.get("actualAt"))
            observed_at = _parse_dt(flight_record.get("observedAt") or data.get("observedAt"))
            status, landed_only = _map_aviationstack_status(flight_record.get("status", "UNKNOWN"))
            if not landed_only and flight_record.get("divertedTo"):
                status = ArrivalStatus.DIVERTED
            operating_service = str(flight_record.get("operatingService", query.service_number))
            aliases = tuple(str(a) for a in flight_record.get("codeshareAliases", []))
            source = str(flight_record.get("source", data.get("source", "LIVE_FLIGHT_API")))
            is_mock = bool(flight_record.get("isMock", data.get("isMock", False)))
            baggage_ready = bool(flight_record.get("baggageClaimReady", False))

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
            res = FetchResult(
                ok=True,
                observation=obs,
                rate_limit_headers=rl_headers,
                top_level_keys=tuple(data.keys()),
            )
    except (KeyError, ValueError, TypeError) as exc:
        return FetchResult(
            ok=False,
            fault=TypedFault(
                kind=FaultKind.SCHEMA_DRIFT,
                provider="FLIGHT_ADAPTER",
                message=redact_secrets(f"Flight payload schema error: {exc}"),
                retryable=False,
                rate_limit_headers=rl_headers,
            ),
            rate_limit_headers=rl_headers,
            top_level_keys=tuple(data.keys()),
        )

    if res.ok and res.observation:
        if deduplicator:
            deduplicator.put(query, now, res)
        if polling_tracker:
            polling_tracker.record(query, res.observation)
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
