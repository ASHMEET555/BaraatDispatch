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
}


def compute_uncertainty_window(
    observation: ArrivalObservation,
    policy: FreshnessPolicy,
    now: datetime,
) -> UncertaintyWindow:
    eta = observation.actual_at or observation.estimated_at or observation.scheduled_at
    age_min = max(0.0, (now - observation.observed_at).total_seconds() / 60.0)
    u_min = round(
        policy.u_base_min + policy.alpha_age * age_min + policy.beta_fog * policy.fog_severity,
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
) -> NormalizationResult:
    """Normalize an arrival observation with freshness, hysteresis, and override protection."""
    clk = clock or SystemClock()
    now = clk.now()

    # 1. Manual override remains authoritative until cleared or expired
    if (
        manual_override is not None
        and not manual_override.cleared
        and manual_override.expires_at > now
    ):
        return NormalizationResult(
            accepted=False,
            action="IGNORED",
            ignored_reason="MANUAL_OVERRIDE_ACTIVE",
        )

    age_min = (now - observation.observed_at).total_seconds() / 60.0
    is_stale = age_min >= policy.stale_after_min

    # 2. A stale feed alone cannot confirm arrival
    if is_stale and observation.status == ArrivalStatus.ARRIVED and observation.actual_at is None:
        return NormalizationResult(
            accepted=False,
            action="IGNORED",
            ignored_reason="STALE_FEED_CANNOT_CONFIRM_ARRIVAL",
        )

    # 3. Reject older or duplicate observations (never compare sequence across different sources)
    if previous is not None:
        if observation.observed_at < previous.observed_at:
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
                and observation.status == previous.status
            ):
                return NormalizationResult(
                    accepted=False,
                    action="IGNORED",
                    ignored_reason="DUPLICATE_OBSERVATION",
                )
        else:
            # Different sources disagree significantly -> surface conflict without overwriting
            prev_eta = previous.actual_at or previous.estimated_at or previous.scheduled_at
            new_eta = observation.actual_at or observation.estimated_at or observation.scheduled_at
            if prev_eta and new_eta:
                diff_min = abs((new_eta - prev_eta).total_seconds() / 60.0)
                if diff_min > policy.slack_min or (
                    observation.status != previous.status
                    and observation.status in EXCEPTION_STATUSES
                ):
                    window = compute_uncertainty_window(previous, policy, now)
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
                            "trustedEta": prev_eta.isoformat(),
                            "conflictingEta": new_eta.isoformat(),
                        },
                    )
                    return NormalizationResult(
                        accepted=True,
                        action="CONFLICT",
                        event=conflict_event,
                        readiness=readiness,
                    )

    window = compute_uncertainty_window(observation, policy, now)
    readiness = _compute_readiness(
        observation, window, policy, confirmed_readiness=confirmed_readiness
    )

    # 4. Immediate exceptions: cancellation, diversion, skipped stop, terminal change
    terminal_changed = bool(observation.raw_provenance.get("terminalChanged", False))
    if observation.status in EXCEPTION_STATUSES or terminal_changed:
        event = NormalizedEvent(
            schema_version=1,
            event_id=f"{wedding_id}-{observation.arrival_id}-exc-{int(observation.observed_at.timestamp())}",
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
            },
        )
        return NormalizationResult(
            accepted=True,
            action="TRIGGER_REPAIR",
            event=event,
            readiness=readiness,
        )

    # 5. Hysteresis check against previous ETA
    if previous is not None:
        prev_eta = previous.actual_at or previous.estimated_at or previous.scheduled_at
        new_eta = observation.actual_at or observation.estimated_at or observation.scheduled_at
        if prev_eta is not None and new_eta is not None:
            delta_min = (new_eta - prev_eta).total_seconds() / 60.0
            abs_delta = abs(delta_min)

            # Within slack -> update estimate only, no repair churn
            if abs_delta <= policy.slack_min and observation.status == previous.status:
                return NormalizationResult(
                    accepted=True,
                    action="UPDATE_ESTIMATE_ONLY",
                    readiness=readiness,
                    consecutive_marginal_count=0,
                )

            # Marginal uncertain crossing (just above slack, low/stale reliability) -> require 2 consecutive
            is_marginal = (
                policy.slack_min < abs_delta <= (policy.slack_min + 5)
                and window.reliability in ("LOW", "STALE")
            )
            if is_marginal:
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
        event_id=f"{wedding_id}-{observation.arrival_id}-{observation.sequence or int(observation.observed_at.timestamp())}",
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
            "scheduledAt": observation.scheduled_at.isoformat(),
            "estimatedAt": eta_iso,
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
