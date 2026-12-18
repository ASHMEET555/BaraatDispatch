"""Tests for arrival normalization, freshness, hysteresis, and overrides (T07, T08)."""

from datetime import datetime, timedelta, timezone

from operations import (
    ArrivalObservation,
    ArrivalStatus,
    FreshnessPolicy,
    FrozenClock,
    ManualOverride,
    Mode,
    normalize,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _obs(
    *,
    observed_at: datetime,
    estimated_at: datetime | None,
    status: ArrivalStatus = ArrivalStatus.DELAYED,
    source: str = "MOCK_TRAIN_API",
    sequence: int | None = 1,
    actual_at: datetime | None = None,
    raw_provenance: dict | None = None,
) -> ArrivalObservation:
    return ArrivalObservation(
        arrival_id="T1",
        mode=Mode.TRAIN,
        source=source,
        service_number="12301",
        service_date="2026-12-18",
        destination="NDLS",
        scheduled_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
        estimated_at=estimated_at,
        actual_at=actual_at,
        status=status,
        observed_at=observed_at,
        received_at=observed_at + timedelta(seconds=2),
        sequence=sequence,
        is_mock=True,
        raw_provenance=raw_provenance or {},
    )


def test_within_slack_updates_estimate_only_without_repair():
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    clock = FrozenClock(now)
    policy = FreshnessPolicy(slack_min=10)

    prev = _obs(
        observed_at=now - timedelta(minutes=5),
        estimated_at=datetime(2026, 12, 19, 5, 10, tzinfo=IST),
        sequence=1,
    )
    curr = _obs(
        observed_at=now,
        estimated_at=datetime(2026, 12, 19, 5, 18, tzinfo=IST),  # +8 min <= 10 min slack
        sequence=2,
    )
    res = normalize(curr, prev, policy, clock)
    assert res.accepted is True
    assert res.action == "UPDATE_ESTIMATE_ONLY"
    assert res.event is None
    assert res.readiness is not None
    assert res.readiness.window.is_heuristic is True


def test_older_and_duplicate_observations_are_rejected():
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    clock = FrozenClock(now)
    policy = FreshnessPolicy()

    prev = _obs(
        observed_at=now,
        estimated_at=datetime(2026, 12, 19, 5, 45, tzinfo=IST),
        sequence=17,
    )
    older = _obs(
        observed_at=now - timedelta(minutes=3),
        estimated_at=datetime(2026, 12, 19, 5, 10, tzinfo=IST),
        sequence=18,
    )
    dup_seq = _obs(
        observed_at=now + timedelta(minutes=1),
        estimated_at=datetime(2026, 12, 19, 5, 45, tzinfo=IST),
        sequence=17,
    )

    assert normalize(older, prev, policy, clock).ignored_reason == "OLDER_OBSERVATION"
    assert normalize(dup_seq, prev, policy, clock).ignored_reason == "DUPLICATE_OR_STALE_SEQUENCE"


def test_stale_feed_cannot_confirm_arrival():
    now = datetime(2026, 12, 19, 5, 30, tzinfo=IST)
    clock = FrozenClock(now)
    policy = FreshnessPolicy(stale_after_min=30)

    stale_arrived = _obs(
        observed_at=now - timedelta(minutes=45),
        estimated_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
        actual_at=None,
        status=ArrivalStatus.ARRIVED,
    )
    res = normalize(stale_arrived, None, policy, clock)
    assert res.accepted is False
    assert res.ignored_reason == "STALE_FEED_CANNOT_CONFIRM_ARRIVAL"


def test_manual_override_blocks_until_expired():
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    clock = FrozenClock(now)
    policy = FreshnessPolicy()
    override = ManualOverride(
        arrival_id="T1",
        estimated_at=datetime(2026, 12, 19, 5, 50, tzinfo=IST),
        status=ArrivalStatus.DELAYED,
        reason="Station master call",
        expires_at=now + timedelta(minutes=15),
    )
    obs = _obs(
        observed_at=now,
        estimated_at=datetime(2026, 12, 19, 5, 10, tzinfo=IST),
    )
    blocked = normalize(obs, None, policy, clock, manual_override=override)
    assert blocked.accepted is False
    assert blocked.ignored_reason == "MANUAL_OVERRIDE_ACTIVE"

    clock.advance(minutes=20)
    expired = normalize(obs, None, policy, clock, manual_override=override)
    assert expired.accepted is True
    assert expired.action == "TRIGGER_REPAIR"


def test_diversion_and_feed_conflict_handling():
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    clock = FrozenClock(now)
    policy = FreshnessPolicy(slack_min=10)

    diverted = _obs(
        observed_at=now,
        estimated_at=datetime(2026, 12, 19, 6, 30, tzinfo=IST),
        status=ArrivalStatus.DIVERTED,
        raw_provenance={"divertedTo": "JAI"},
    )
    res_div = normalize(diverted, None, policy, clock)
    assert res_div.accepted is True
    assert res_div.event is not None
    assert res_div.event.event_type == "ARRIVAL_EXCEPTION"
    assert res_div.event.payload["divertedTo"] == "JAI"

    # Conflicting source disagrees beyond slack
    trusted = _obs(
        observed_at=now - timedelta(minutes=2),
        estimated_at=datetime(2026, 12, 19, 5, 45, tzinfo=IST),
        source="MOCK_TRAIN_API",
        sequence=10,
    )
    conflicting = _obs(
        observed_at=now,
        estimated_at=datetime(2026, 12, 19, 5, 10, tzinfo=IST),
        source="SECONDARY_FEED",
        sequence=1,
    )
    res_conflict = normalize(conflicting, trusted, policy, clock)
    assert res_conflict.action == "CONFLICT"
    assert res_conflict.event is not None
    assert res_conflict.event.event_type == "FEED_CONFLICT"
    # Preserves last trusted ETA in readiness
    assert res_conflict.readiness is not None
    assert res_conflict.readiness.window.eta == datetime(2026, 12, 19, 5, 45, tzinfo=IST)


def test_cross_provider_sequence_not_compared_and_confirmed_readiness_preserved():
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    clock = FrozenClock(now)
    policy = FreshnessPolicy(slack_min=10)
    confirmed = datetime(2026, 12, 19, 5, 25, tzinfo=IST)

    src_a = _obs(
        observed_at=now - timedelta(minutes=2),
        estimated_at=datetime(2026, 12, 19, 5, 10, tzinfo=IST),
        source="PROVIDER_A",
        sequence=50,
    )
    src_b = _obs(
        observed_at=now,
        estimated_at=datetime(2026, 12, 19, 5, 15, tzinfo=IST),
        source="PROVIDER_B",
        sequence=1,  # Lower sequence across a different source must NOT be rejected
    )
    res = normalize(src_b, src_a, policy, clock, confirmed_readiness=confirmed)
    assert res.accepted is True
    assert res.ignored_reason is None
    assert res.readiness is not None
    assert res.readiness.confirmed_readiness == confirmed


def test_marginal_crossing_requires_two_consecutive_while_early_and_failures_immediate():
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    clock = FrozenClock(now)
    policy = FreshnessPolicy(slack_min=10, marginal_band_min=5, fog_severity=0.8)

    prev = _obs(
        observed_at=now - timedelta(minutes=5),
        estimated_at=datetime(2026, 12, 19, 5, 10, tzinfo=IST),
        sequence=1,
    )
    # +12 min delay is marginal (10 < 12 <= 15) under fog -> PENDING_CONFIRMATION first
    marginal_1 = _obs(
        observed_at=now,
        estimated_at=datetime(2026, 12, 19, 5, 22, tzinfo=IST),
        sequence=2,
    )
    r1 = normalize(marginal_1, prev, policy, clock)
    assert r1.action == "PENDING_CONFIRMATION"
    assert r1.consecutive_marginal_count == 1

    marginal_2 = _obs(
        observed_at=now + timedelta(minutes=1),
        estimated_at=datetime(2026, 12, 19, 5, 23, tzinfo=IST),
        sequence=3,
    )
    clock.advance(minutes=1)
    r2 = normalize(
        marginal_2,
        marginal_1,
        policy,
        clock,
        previous_marginal_count=r1.consecutive_marginal_count,
    )
    assert r2.action == "TRIGGER_REPAIR"

    # Early readiness (-14 min) triggers immediately without waiting 2 observations
    early = _obs(
        observed_at=now + timedelta(minutes=2),
        estimated_at=datetime(2026, 12, 19, 4, 56, tzinfo=IST),
        sequence=4,
    )
    clock.advance(minutes=1)
    r_early = normalize(early, prev, policy, clock)
    assert r_early.action == "TRIGGER_REPAIR"

    # Vehicle failure / confirmed violation triggers immediately
    r_fail = normalize(marginal_1, prev, policy, clock, vehicle_failure=True)
    assert r_fail.action == "TRIGGER_REPAIR"
    assert r_fail.event is not None and r_fail.event.event_type == "ARRIVAL_EXCEPTION"


def test_missing_timestamps_remain_unknown_and_rescheduled_or_platform_change_triggers():
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    clock = FrozenClock(now)
    policy = FreshnessPolicy()

    unknown_obs = ArrivalObservation(
        arrival_id="T1",
        mode=Mode.TRAIN,
        source="MOCK_TRAIN_API",
        service_number="12301",
        service_date="2026-12-18",
        destination="NDLS",
        scheduled_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
        estimated_at=None,
        actual_at=None,
        status=ArrivalStatus.UNKNOWN,
        observed_at=None,
        received_at=now,
        is_mock=True,
    )
    res_unknown = normalize(unknown_obs, None, policy, clock)
    assert res_unknown.readiness is not None
    assert res_unknown.readiness.window.eta is None
    assert res_unknown.readiness.window.reliability == "UNKNOWN"
    assert res_unknown.readiness.predicted_readiness is None

    prev_plat = ArrivalObservation(
        arrival_id="T1",
        mode=Mode.TRAIN,
        source="MOCK_TRAIN_API",
        service_number="12301",
        service_date="2026-12-18",
        destination="NDLS",
        scheduled_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
        estimated_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
        actual_at=None,
        status=ArrivalStatus.ON_TIME,
        observed_at=now - timedelta(minutes=2),
        received_at=now - timedelta(minutes=2),
        terminal_or_platform="Platform 1",
        sequence=1,
        is_mock=True,
    )
    changed_plat = ArrivalObservation(
        arrival_id="T1",
        mode=Mode.TRAIN,
        source="MOCK_TRAIN_API",
        service_number="12301",
        service_date="2026-12-18",
        destination="NDLS",
        scheduled_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
        estimated_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
        actual_at=None,
        status=ArrivalStatus.ON_TIME,
        observed_at=now,
        received_at=now,
        terminal_or_platform="Platform 4",
        sequence=2,
        is_mock=True,
    )
    res_plat = normalize(changed_plat, prev_plat, policy, clock)
    assert res_plat.event is not None and res_plat.event.event_type == "ARRIVAL_EXCEPTION"
    assert res_plat.event.payload["terminalChanged"] is True
