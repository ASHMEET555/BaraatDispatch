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
