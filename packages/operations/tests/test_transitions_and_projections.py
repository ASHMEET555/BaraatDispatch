"""Tests for driver transitions, roster locks, idempotency, and scoped projections (T09, T10)."""

from datetime import datetime, timedelta, timezone
import pytest

from operations import (
    ActorContext,
    Cab,
    CommitmentLevel,
    DriverCommand,
    DriverProjection,
    FrozenClock,
    Group,
    GuestProjection,
    ReadinessState,
    Run,
    RunState,
    TransitionPatch,
    TransitionRejection,
    WeddingSnapshot,
    message,
    project,
    transition,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _snapshot() -> WeddingSnapshot:
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    return WeddingSnapshot(
        wedding_id="101",
        timezone="Asia/Kolkata",
        revision=3,
        coordinator_contact="+91-00000-00000",
        last_sync_at=now,
        is_mock=True,
        groups={
            "G1": Group(
                group_id="G1",
                family_name="Sharma",
                arrival_id="T1",
                origin_meeting_point="Gate 2",
                destination="Hotel",
                people=2,
                bags=1,
                assistance_needs=False,
                priority=True,
                max_wait_min=20,
                predicted_readiness=datetime(2026, 12, 19, 5, 5, tzinfo=IST),
                assigned_run_id="RUN-1",
            ),
            "G2": Group(
                group_id="G2",
                family_name="Mehta",
                arrival_id="T1",
                origin_meeting_point="Gate 2",
                destination="Hotel",
                people=2,
                bags=2,
                assistance_needs=False,
                priority=False,
                max_wait_min=30,
                predicted_readiness=datetime(2026, 12, 19, 5, 10, tzinfo=IST),
                assigned_run_id="RUN-1",
            ),
        },
        cabs={
            "CAB-01": Cab(
                cab_id="CAB-01",
                driver_id="DRV-1",
                vehicle_label="White Innova",
                registration="DL-XX-0001",
                usable_seats=4,
                bag_capacity=4,
            )
        },
        runs={
            "RUN-1": Run(
                run_id="RUN-1",
                cab_id="CAB-01",
                driver_id="DRV-1",
                origin="Gate 2",
                destination="Hotel",
                departure=datetime(2026, 12, 19, 5, 15, tzinfo=IST),
                expected_finish=datetime(2026, 12, 19, 5, 45, tzinfo=IST),
                turnaround_min=15,
                group_ids=("G1", "G2"),
                commitment=CommitmentLevel.SOFT,
                state=RunState.ASSIGNED,
                version=1,
            )
        },
    )


def test_driver_full_lifecycle_and_partial_boarding():
    snap = _snapshot()
    driver = ActorContext(actor_id="DRV-1", role="DRIVER", wedding_id="101")
    idem: dict = {}

    # 1. CONFIRM
    p1 = transition(
        snap,
        driver,
        DriverCommand("RUN-1", "CONFIRM", expected_revision=3, run_version=1, idempotency_key="k1"),
        idempotency_store=idem,
    )
    assert isinstance(p1, TransitionPatch)
    assert p1.run.state == RunState.CONFIRMED

    # Idempotent replay (double tap) returns same patch without advancing again
    p1_dup = transition(
        snap,
        driver,
        DriverCommand("RUN-1", "CONFIRM", expected_revision=3, run_version=1, idempotency_key="k1"),
        idempotency_store=idem,
    )
    assert isinstance(p1_dup, TransitionPatch)
    assert p1_dup.idempotent_replay is True

    # 2. START_JOURNEY locks roster
    snap2 = WeddingSnapshot(
        wedding_id=snap.wedding_id,
        timezone=snap.timezone,
        revision=p1.new_revision,
        groups=snap.groups,
        cabs=snap.cabs,
        runs={"RUN-1": p1.run},
    )
    p2 = transition(
        snap2,
        driver,
        DriverCommand("RUN-1", "START_JOURNEY", expected_revision=4, run_version=2, idempotency_key="k2"),
    )
    assert isinstance(p2, TransitionPatch)
    assert p2.run.state == RunState.EN_ROUTE
    assert p2.run.commitment == CommitmentLevel.LOCKED

    # 3. ARRIVE at Gate 2
    snap3 = WeddingSnapshot(
        wedding_id=snap.wedding_id,
        timezone=snap.timezone,
        revision=p2.new_revision,
        groups=snap.groups,
        cabs=snap.cabs,
        runs={"RUN-1": p2.run},
    )
    p3 = transition(
        snap3,
        driver,
        DriverCommand(
            "RUN-1",
            "ARRIVE",
            expected_revision=5,
            run_version=3,
            idempotency_key="k3",
            meeting_point="Gate 2",
        ),
    )
    assert isinstance(p3, TransitionPatch)
    assert p3.run.state == RunState.ARRIVED
    assert p3.changed_group_states["G1"] == ReadinessState.VEHICLE_AT_MEETING_POINT

    # 4. Partial boarding: board G1, mark G2 no-show -> requires coordinator ack, moves to PICKED_UP
    snap4 = WeddingSnapshot(
        wedding_id=snap.wedding_id,
        timezone=snap.timezone,
        revision=p3.new_revision,
        groups=snap.groups,
        cabs=snap.cabs,
        runs={"RUN-1": p3.run},
    )
    p4 = transition(
        snap4,
        driver,
        DriverCommand("RUN-1", "BOARD_GROUP", expected_revision=6, run_version=4, idempotency_key="k4", group_id="G1"),
    )
    assert isinstance(p4, TransitionPatch)
    assert p4.run.state == RunState.ARRIVED  # Still waiting on G2

    snap5 = WeddingSnapshot(
        wedding_id=snap.wedding_id,
        timezone=snap.timezone,
        revision=p4.new_revision,
        groups=snap.groups,
        cabs=snap.cabs,
        runs={"RUN-1": p4.run},
    )
    p5 = transition(
        snap5,
        driver,
        DriverCommand("RUN-1", "MARK_NO_SHOW", expected_revision=7, run_version=5, idempotency_key="k5", group_id="G2"),
    )
    assert isinstance(p5, TransitionPatch)
    assert p5.run.state == RunState.PICKED_UP
    assert p5.requires_coordinator_ack is True

    # 5. COMPLETE
    snap6 = WeddingSnapshot(
        wedding_id=snap.wedding_id,
        timezone=snap.timezone,
        revision=p5.new_revision,
        groups=snap.groups,
        cabs=snap.cabs,
        runs={"RUN-1": p5.run},
    )
    p6 = transition(
        snap6,
        driver,
        DriverCommand("RUN-1", "COMPLETE", expected_revision=8, run_version=6, idempotency_key="k6"),
    )
    assert isinstance(p6, TransitionPatch)
    assert p6.run.state == RunState.COMPLETED


def test_stale_revision_returns_409_and_wrong_driver_403():
    snap = _snapshot()
    driver = ActorContext(actor_id="DRV-1", role="DRIVER", wedding_id="101")
    other_driver = ActorContext(actor_id="DRV-99", role="DRIVER", wedding_id="101")

    stale = transition(
        snap,
        driver,
        DriverCommand("RUN-1", "CONFIRM", expected_revision=1, run_version=1, idempotency_key="k-stale"),
    )
    assert isinstance(stale, TransitionRejection)
    assert stale.status_code == 409
    assert stale.code == "STALE_VERSION"

    forbidden = transition(
        snap,
        other_driver,
        DriverCommand("RUN-1", "CONFIRM", expected_revision=3, run_version=1, idempotency_key="k-other"),
    )
    assert isinstance(forbidden, TransitionRejection)
    assert forbidden.status_code == 403


def test_guest_projection_hides_other_families_and_gates_approach_instruction():
    snap = _snapshot()
    clock = FrozenClock(datetime(2026, 12, 19, 4, 45, tzinfo=IST))
    guest_g1 = ActorContext(actor_id="USR-G1", role="GUEST", wedding_id="101", group_id="G1")

    # Before driver arrives: guest stays indoors, meeting_point hidden
    proj_wait = project(snap, guest_g1, clock=clock)
    assert isinstance(proj_wait, GuestProjection)
    assert proj_wait.approach_instruction is False
    assert proj_wait.meeting_point is None
    assert proj_wait.message_key == "guest.status.wait_indoors"

    # Cross-family / wrong tenant access raises PermissionError
    wrong_group = ActorContext(actor_id="USR-G1", role="GUEST", wedding_id="101", group_id="G999")
    with pytest.raises(PermissionError):
        project(snap, wrong_group, clock=clock)

    # After driver arrives at Gate 2: approach_instruction=True
    arrived_run = Run(
        run_id="RUN-1",
        cab_id="CAB-01",
        driver_id="DRV-1",
        origin="Gate 2",
        destination="Hotel",
        departure=datetime(2026, 12, 19, 5, 15, tzinfo=IST),
        expected_finish=datetime(2026, 12, 19, 5, 45, tzinfo=IST),
        turnaround_min=15,
        group_ids=("G1", "G2"),
        commitment=CommitmentLevel.LOCKED,
        state=RunState.ARRIVED,
        version=4,
        meeting_point_confirmed="Gate 2",
    )
    snap_arrived = WeddingSnapshot(
        wedding_id=snap.wedding_id,
        timezone=snap.timezone,
        revision=6,
        groups=snap.groups,
        cabs=snap.cabs,
        runs={"RUN-1": arrived_run},
        coordinator_contact=snap.coordinator_contact,
        last_sync_at=snap.last_sync_at,
        is_mock=True,
    )
    proj_arrived = project(snap_arrived, guest_g1, clock=clock)
    assert isinstance(proj_arrived, GuestProjection)
    assert proj_arrived.approach_instruction is True
    assert proj_arrived.meeting_point == "Gate 2"
    assert proj_arrived.message_key == "guest.status.approach_meeting_point"


def test_driver_projection_and_superseded_message():
    snap = _snapshot()
    driver = ActorContext(actor_id="DRV-1", role="DRIVER", wedding_id="101")
    proj = project(snap, driver)
    assert isinstance(proj, DriverProjection)
    assert proj.next_legal_action == "CONFIRM"
    assert proj.total_people == 4
    assert proj.total_bags == 3

    guest_g2 = ActorContext(actor_id="USR-G2", role="GUEST", wedding_id="101", group_id="G2")
    msg = message(
        {
            "weddingId": "101",
            "revision": 7,
            "changeKind": "REASSIGNED",
            "supersededForRecipientIds": ["G2"],
            "guestUpdates": {"G2": {"messageKey": "guest.status.wait_indoors"}},
        },
        guest_g2,
    )
    assert msg.suppressed is True
