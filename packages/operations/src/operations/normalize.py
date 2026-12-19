"""Arrival normalization, freshness, uncertainty windows, hysteresis, and readiness."""

from __future__ import annotations

from datetime import datetime, timedelta

from .models import (
    ArrivalObservation,
    ArrivalStatus,
    Clock,
    FreshnessPolicy,
    ManualOverride,
    NormalizationResult,
    NormalizedEvent,
    ReadinessEstimate,
    ReadinessState,
    SystemClock,
    UncertaintyWindow,
)


EXCEPTION_STATUSES = {
    ArrivalStatus.CANCELLED,
    ArrivalStatus.DIVERTED,
    ArrivalStatus.SKIPPED_STOP,
    ArrivalStatus.RESCHEDULED,
    ArrivalStatus.INCIDENT,
}


def compute_uncertainty_window(
    observation: ArrivalObservation,
    policy: FreshnessPolicy,
    now: datetime,
    *,
    weather_uncertainty_min: float = 0.0,
) -> UncertaintyWindow:
    # Missing timestamps remain unknown (never substitute 0 delay or current time)
    eta = observation.actual_at or observation.estimated_at
    if observation.observed_at is None:
        return UncertaintyWindow(
            eta=eta,
            earliest=None,
            latest=None,
            uncertainty_min=None,
            age_min=None,
            reliability="UNKNOWN",
            is_heuristic=True,
        )

    age_min = max(0.0, (now - observation.observed_at).total_seconds() / 60.0)
    extra_weather = max(0.0, float(weather_uncertainty_min))
    u_min = round(
        policy.u_base_min
        + policy.alpha_age * age_min
        + policy.beta_fog * policy.fog_severity
        + extra_weather,
        2,
    )

    if age_min >= policy.stale_after_min:
        reliability = "STALE"
    elif u_min <= 10.0:
        reliability = "HIGH"
    elif u_min <= 25.0:
        reliability = "MEDIUM"
    else:
        reliability = "LOW"

    earliest = eta - timedelta(minutes=u_min) if eta is not None else None
    latest = eta + timedelta(minutes=u_min) if eta is not None else None
    return UncertaintyWindow(
        eta=eta,
        earliest=earliest,
        latest=latest,
        uncertainty_min=u_min,
        age_min=round(age_min, 2),
        reliability=reliability,
        is_heuristic=True,
    )


def _compute_readiness(
    observation: ArrivalObservation,
    window: UncertaintyWindow,
    policy: FreshnessPolicy,
    confirmed_readiness: datetime | None = None,
) -> ReadinessEstimate:
    eta = window.eta
    predicted = eta + timedelta(minutes=policy.exit_buffer_min) if eta is not None else None

    if confirmed_readiness is not None:
        state = ReadinessState.READY_FOR_PICKUP
    elif observation.status == ArrivalStatus.ARRIVED:
        state = (
            ReadinessState.WAITING_INDOORS
            if observation.mode.value == "FLIGHT" and not observation.baggage_ready
            else ReadinessState.ARRIVED_AT_STATION
        )
    else:
        state = ReadinessState.EXPECTED_ARRIVAL

    return ReadinessEstimate(
        arrival_id=observation.arrival_id,
        predicted_readiness=predicted,
        confirmed_readiness=confirmed_readiness,
        state=state,
        window=window,
    )


def normalize(
    observation: ArrivalObservation,
    previous: ArrivalObservation | None,
    policy: FreshnessPolicy,
    clock: Clock | None = None,
    *,
    wedding_id: str = "101",
    manual_override: ManualOverride | None = None,
    confirmed_readiness: datetime | None = None,
    previous_marginal_count: int = 0,
    confirmed_violation: bool = False,
    vehicle_failure: bool = False,
    weather_uncertainty_min: float = 0.0,
) -> NormalizationResult:
    """Normalize an arrival observation with freshness, hysteresis, and override protection."""
    clk = clock or SystemClock()
    now = clk.now()

    # 1. Manual override remains authoritative until cleared or expired
    if (
        manual_override is not None
        and manual_override.arrival_id == observation.arrival_id
        and not manual_override.cleared
        and manual_override.expires_at > now
    ):
        return NormalizationResult(
            accepted=False,
            action="IGNORED",
            ignored_reason="MANUAL_OVERRIDE_ACTIVE",
        )

    age_min = (
        (now - observation.observed_at).total_seconds() / 60.0
        if observation.observed_at is not None
        else None
    )
    is_stale = age_min is None or age_min >= policy.stale_after_min

    # 2. A stale or un-timestamped feed alone cannot confirm arrival
    if is_stale and observation.status == ArrivalStatus.ARRIVED and (
        previous is None or previous.status != ArrivalStatus.ARRIVED
    ):
        return NormalizationResult(
            accepted=False,
            action="IGNORED",
            ignored_reason="STALE_FEED_CANNOT_CONFIRM_ARRIVAL",
        )

    # 3. Reject older or duplicate observations per source+service (never compare sequence across providers)
    if previous is not None:
        if (
            observation.observed_at is not None
            and previous.observed_at is not None
            and observation.observed_at < previous.observed_at
            and observation.source == previous.source
        ):
            return NormalizationResult(
                accepted=False,
                action="IGNORED",
                ignored_reason="OLDER_OBSERVATION",
            )
        if observation.source == previous.source:
            if (
                observation.sequence is not None
                and previous.sequence is not None
                and observation.sequence <= previous.sequence
            ):
                return NormalizationResult(
                    accepted=False,
                    action="IGNORED",
                    ignored_reason="DUPLICATE_OR_STALE_SEQUENCE",
                )
            if (
                observation.observed_at == previous.observed_at
                and observation.estimated_at == previous.estimated_at
                and observation.actual_at == previous.actual_at
                and observation.status == previous.status
            ):
                return NormalizationResult(
                    accepted=False,
                    action="IGNORED",
                    ignored_reason="DUPLICATE_OBSERVATION",
                )
        else:
            # Different sources disagree significantly -> surface conflict while preserving last trusted data
            prev_eta = previous.actual_at or previous.estimated_at
            new_eta = observation.actual_at or observation.estimated_at
            eta_conflict = (
                prev_eta is not None
                and new_eta is not None
                and abs((new_eta - prev_eta).total_seconds() / 60.0) > policy.slack_min
            )
            status_conflict = observation.status != previous.status and (
                observation.status in EXCEPTION_STATUSES or previous.status in EXCEPTION_STATUSES
            )
            if eta_conflict or status_conflict:
                window = compute_uncertainty_window(
                    previous, policy, now, weather_uncertainty_min=weather_uncertainty_min
                )
                readiness = _compute_readiness(
                    previous, window, policy, confirmed_readiness=confirmed_readiness
                )
                conflict_event = NormalizedEvent(
                    schema_version=1,
                    event_id=f"{wedding_id}-{observation.arrival_id}-conflict-{int(now.timestamp())}",
                    wedding_id=wedding_id,
                    event_type="FEED_CONFLICT",
                    source=observation.source,
                    observed_at=observation.observed_at,
                    received_at=observation.received_at,
                    is_mock=observation.is_mock,
                    payload={
                        "arrivalId": observation.arrival_id,
                        "trustedSource": previous.source,
                        "conflictingSource": observation.source,
                        "trustedEta": prev_eta.isoformat() if prev_eta else None,
                        "conflictingEta": new_eta.isoformat() if new_eta else None,
                        "trustedStatus": previous.status.value,
                        "conflictingStatus": observation.status.value,
                    },
                )
                return NormalizationResult(
                    accepted=True,
                    action="CONFLICT",
                    event=conflict_event,
                    readiness=readiness,
                )

    window = compute_uncertainty_window(
        observation, policy, now, weather_uncertainty_min=weather_uncertainty_min
    )
    readiness = _compute_readiness(
        observation, window, policy, confirmed_readiness=confirmed_readiness
    )
    obs_ts = int((observation.observed_at or observation.received_at).timestamp())

    # 4. Immediate exceptions: cancellation, diversion, skipped stop, rescheduled, terminal change, vehicle failure, confirmed violation
    terminal_changed = bool(observation.raw_provenance.get("terminalChanged", False)) or (
        previous is not None
        and previous.terminal_or_platform is not None
        and observation.terminal_or_platform is not None
        and previous.terminal_or_platform != observation.terminal_or_platform
    )
    if (
        observation.status in EXCEPTION_STATUSES
        or terminal_changed
        or vehicle_failure
        or confirmed_violation
    ):
        event = NormalizedEvent(
            schema_version=1,
            event_id=f"{wedding_id}-{observation.arrival_id}-exc-{obs_ts}",
            wedding_id=wedding_id,
            event_type="ARRIVAL_EXCEPTION",
            source=observation.source,
            observed_at=observation.observed_at,
            received_at=observation.received_at,
            is_mock=observation.is_mock,
            payload={
                "arrivalId": observation.arrival_id,
                "mode": observation.mode.value,
                "status": observation.status.value,
                "terminalOrPlatform": observation.terminal_or_platform,
                "terminalChanged": terminal_changed,
                "divertedTo": observation.raw_provenance.get("divertedTo"),
                "vehicleFailure": vehicle_failure,
                "confirmedViolation": confirmed_violation,
            },
        )
        return NormalizationResult(
            accepted=True,
            action="TRIGGER_REPAIR",
            event=event,
            readiness=readiness,
        )

    # 5. Hysteresis check against previous ETA (never suppress early readiness or confirmed updates)
    if previous is not None:
        prev_eta = previous.actual_at or previous.estimated_at
        new_eta = observation.actual_at or observation.estimated_at
        if prev_eta is not None and new_eta is not None:
            delta_min = (new_eta - prev_eta).total_seconds() / 60.0
            abs_delta = abs(delta_min)

            # Within slack -> update estimate only, unless confirming a pending marginal crossing
            if (
                abs_delta <= policy.slack_min
                and observation.status == previous.status
                and not (previous_marginal_count > 0 and delta_min >= 0)
            ):
                return NormalizationResult(
                    accepted=True,
                    action="UPDATE_ESTIMATE_ONLY",
                    readiness=readiness,
                    consecutive_marginal_count=0,
                )

            # Early readiness (delta_min < -slack_min) immediately triggers repair;
            # marginal uncertain delay crossing requires 2 consecutive observations
            is_marginal_delay = (
                (
                    (
                        delta_min > policy.slack_min
                        and delta_min <= (policy.slack_min + policy.marginal_band_min)
                    )
                    or (previous_marginal_count > 0 and delta_min >= 0)
                )
                and observation.actual_at is None
                and window.reliability in ("MEDIUM", "LOW", "STALE", "UNKNOWN")
            )
            if is_marginal_delay:
                count = previous_marginal_count + 1
                if count < policy.marginal_confirmations_required:
                    return NormalizationResult(
                        accepted=True,
                        action="PENDING_CONFIRMATION",
                        readiness=readiness,
                        consecutive_marginal_count=count,
                    )

    # 6. Significant change or first observation -> emit ARRIVAL_UPDATED
    eta_iso = window.eta.isoformat() if window.eta else None
    event = NormalizedEvent(
        schema_version=1,
        event_id=f"{wedding_id}-{observation.arrival_id}-{observation.sequence or obs_ts}",
        wedding_id=wedding_id,
        event_type="ARRIVAL_UPDATED",
        source=observation.source,
        observed_at=observation.observed_at,
        received_at=observation.received_at,
        is_mock=observation.is_mock,
        payload={
            "arrivalId": observation.arrival_id,
            "mode": observation.mode.value,
            "serviceDate": observation.service_date,
            "destination": observation.destination,
            "scheduledAt": (
                observation.scheduled_at.isoformat() if observation.scheduled_at else None
            ),
            "estimatedAt": eta_iso,
            "actualAt": observation.actual_at.isoformat() if observation.actual_at else None,
            "status": observation.status.value,
            "sequence": observation.sequence,
            "predictedReadiness": (
                readiness.predicted_readiness.isoformat()
                if readiness.predicted_readiness
                else None
            ),
            "confirmedReadiness": (
                readiness.confirmed_readiness.isoformat()
                if readiness.confirmed_readiness
                else None
            ),
        },
    )
    return NormalizationResult(
        accepted=True,
        action="TRIGGER_REPAIR",
        event=event,
        readiness=readiness,
        consecutive_marginal_count=0,
    )
