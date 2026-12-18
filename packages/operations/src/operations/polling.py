"""Quota-aware polling policies, planner, and independent source health reporting."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .models import ArrivalQuery, Clock, FaultKind, Mode, SystemClock, TypedFault
from .providers import CircuitBreaker, PollingTracker, QueryDeduplicator


class SourceHealthState(str, Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    RATE_LIMITED = "RATE_LIMITED"
    AUTH_ERROR = "AUTH_ERROR"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"
    OFFLINE = "OFFLINE"
    MOCK_ONLY = "MOCK_ONLY"


@dataclass(frozen=True)
class PollingPolicy:
    provider_name: str
    mode: Mode
    near_arrival_interval_s: int = 120
    min_interval_s: int = 300
    far_interval_s: int = 900
    near_arrival_window_min: int = 90
    far_window_min: int = 360
    monthly_quota: int | None = None
    quota_reserve: int = 5
    minute_quota_reserve: int = 1
    free_tier_mode: bool = True
    penalize_429_quota: bool = False


@dataclass(frozen=True)
class ProviderConfig:
    provider_name: str
    base_url: str
    policy: PollingPolicy
    is_mock: bool = False


RAILRADAR_POLICY = PollingPolicy(
    provider_name="railradar",
    mode=Mode.TRAIN,
    near_arrival_interval_s=180,
    min_interval_s=360,
    far_interval_s=1200,
    monthly_quota=None,  # Governed by X-RateLimit-Remaining-Month & -Min headers
    quota_reserve=10,
    minute_quota_reserve=2,
    free_tier_mode=True,
    penalize_429_quota=True,  # RailRadar 429 responses still count against quota
)

AVIATIONSTACK_POLICY = PollingPolicy(
    provider_name="aviationstack",
    mode=Mode.FLIGHT,
    near_arrival_interval_s=300,
    min_interval_s=900,
    far_interval_s=1800,
    monthly_quota=100,  # Aviationstack free-tier 100 req/month
    quota_reserve=5,
    minute_quota_reserve=1,
    free_tier_mode=True,
    penalize_429_quota=False,
)


@dataclass(frozen=True)
class PollDecision:
    should_poll: bool
    reason: str
    next_interval_s: int | None = None
    deduplicated_key: str | None = None


@dataclass(frozen=True)
class SourceHealth:
    mode: Mode
    provider_name: str
    state: SourceHealthState
    last_success_at: datetime | None
    last_attempt_at: datetime | None
    data_age_sec: int | None
    consecutive_failures: int
    retry_after_sec: int | None
    quota_remaining: int | None
    is_mock: bool
    feed_conflict: bool
    manual_recovery_recommended: bool
    detail: str = ""


def parse_quota_remaining(rate_limit_headers: dict[str, str]) -> tuple[int | None, int | None]:
    """Extract (remaining_month, remaining_min) from captured rate-limit headers."""
    rem_month: int | None = None
    rem_min: int | None = None
    for k, v in rate_limit_headers.items():
        lk = k.lower()
        if lk == "x-ratelimit-remaining-month":
            try:
                rem_month = int(v.strip())
            except ValueError:
                pass
        elif lk == "x-ratelimit-remaining-min":
            try:
                rem_min = int(v.strip())
            except ValueError:
                pass
    return rem_month, rem_min


class PollingPlanner:
    """Evaluates whether to poll a service based on completion, cache, quota, and ETA proximity."""

    def evaluate_poll(
        self,
        query: ArrivalQuery,
        *,
        policy: PollingPolicy,
        eta: datetime | None = None,
        clock: Clock | None = None,
        circuit_breaker: CircuitBreaker | None = None,
        polling_tracker: PollingTracker | None = None,
        deduplicator: QueryDeduplicator | None = None,
        quota_remaining_month: int | None = None,
        quota_remaining_min: int | None = None,
        retry_after_until: datetime | None = None,
    ) -> PollDecision:
        now = (clock or SystemClock()).now()

        if polling_tracker and polling_tracker.get_completed(query) is not None:
            return PollDecision(
                should_poll=False,
                reason="SKIP_COMPLETED",
                next_interval_s=None,
            )

        if deduplicator and deduplicator.get(query, now) is not None:
            dedup_key = f"{query.mode.value}:{query.service_number.upper()}:{query.service_date}:{query.destination.upper()}"
            return PollDecision(
                should_poll=False,
                reason="DEDUPLICATED",
                next_interval_s=policy.min_interval_s,
                deduplicated_key=dedup_key,
            )

        if retry_after_until is not None and retry_after_until > now:
            wait_s = max(1, int((retry_after_until - now).total_seconds()))
            return PollDecision(
                should_poll=False,
                reason="RETRY_AFTER_COOLDOWN",
                next_interval_s=wait_s,
            )

        if circuit_breaker and circuit_breaker.is_open(now):
            return PollDecision(
                should_poll=False,
                reason="CIRCUIT_OPEN",
                next_interval_s=int(circuit_breaker.recovery_timeout_s),
            )

        if (
            quota_remaining_month is not None
            and quota_remaining_month <= policy.quota_reserve
        ):
            return PollDecision(
                should_poll=False,
                reason="MONTHLY_QUOTA_RESERVE_REACHED",
                next_interval_s=None,
            )

        if (
            quota_remaining_min is not None
            and quota_remaining_min <= policy.minute_quota_reserve
        ):
            return PollDecision(
                should_poll=False,
                reason="MINUTE_QUOTA_RESERVE_REACHED",
                next_interval_s=60,
            )

        # Scale cadence by arrival proximity within remaining quota
        interval_s = policy.min_interval_s
        if eta is not None:
            minutes_to_eta = (eta - now).total_seconds() / 60.0
            if minutes_to_eta <= policy.near_arrival_window_min:
                interval_s = policy.near_arrival_interval_s
            elif minutes_to_eta > policy.far_window_min:
                interval_s = policy.far_interval_s

        # Conserve quota when remaining monthly budget is tight
        if quota_remaining_month is not None and quota_remaining_month <= (policy.quota_reserve * 3):
            interval_s = max(interval_s * 2, policy.far_interval_s)

        return PollDecision(
            should_poll=True,
            reason="POLL_ALLOWED",
            next_interval_s=interval_s,
        )


def build_source_health(
    *,
    mode: Mode,
    provider_name: str,
    last_success_at: datetime | None,
    last_attempt_at: datetime | None,
    consecutive_failures: int = 0,
    last_fault: TypedFault | None = None,
    circuit_breaker: CircuitBreaker | None = None,
    quota_remaining: int | None = None,
    is_mock: bool = False,
    feed_conflict: bool = False,
    stale_after_sec: int = 1800,
    clock: Clock | None = None,
) -> SourceHealth:
    """Compute an independent SourceHealth snapshot for TRAIN or FLIGHT."""
    now = (clock or SystemClock()).now()
    data_age_sec = (
        max(0, int((now - last_success_at).total_seconds()))
        if last_success_at is not None
        else None
    )
    retry_after_sec = last_fault.retry_after_seconds if last_fault else None

    if is_mock:
        state = SourceHealthState.MOCK_ONLY
        manual_rec = False
        detail = "Running on synthetic mock/fixture data."
    elif circuit_breaker and circuit_breaker.is_open(now):
        state = SourceHealthState.CIRCUIT_OPEN
        manual_rec = True
        detail = "Circuit breaker open after repeated failures."
    elif last_fault and last_fault.kind in (
        FaultKind.INVALID_CREDENTIALS,
        FaultKind.FORBIDDEN,
        FaultKind.CONFIG_OR_PLAN_RESTRICTED,
    ):
        state = SourceHealthState.AUTH_ERROR
        manual_rec = True
        detail = last_fault.message
    elif last_fault and last_fault.kind == FaultKind.RATE_LIMIT:
        state = SourceHealthState.RATE_LIMITED
        manual_rec = True
        detail = last_fault.message
    elif consecutive_failures >= 3 or (last_success_at is None and last_fault is not None):
        state = SourceHealthState.OFFLINE
        manual_rec = True
        detail = last_fault.message if last_fault else "Provider unreachable."
    elif consecutive_failures > 0 or feed_conflict or (
        data_age_sec is not None and data_age_sec >= stale_after_sec
    ):
        state = SourceHealthState.DEGRADED
        manual_rec = True
        detail = last_fault.message if last_fault else "Feed stale or conflicting."
    else:
        state = SourceHealthState.HEALTHY
        manual_rec = False
        detail = "Live feed healthy."

    return SourceHealth(
        mode=mode,
        provider_name=provider_name,
        state=state,
        last_success_at=last_success_at,
        last_attempt_at=last_attempt_at,
        data_age_sec=data_age_sec,
        consecutive_failures=consecutive_failures,
        retry_after_sec=retry_after_sec,
        quota_remaining=quota_remaining,
        is_mock=is_mock,
        feed_conflict=feed_conflict,
        manual_recovery_recommended=manual_rec,
        detail=detail,
    )
