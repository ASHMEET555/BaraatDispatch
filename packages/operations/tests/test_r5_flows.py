"""R5 test suite: Aviationstack timezone normalization, issue/handoff, races, isolation, and inbox."""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json

from operations import (
    ActorContext,
    ArrivalQuery,
    ArrivalStatus,
    Cab,
    CommitmentLevel,
    DriverCommand,
    DriverProjection,
    FrozenClock,
    Group,
    GuestProjection,
    HttpResponse,
    IssueKind,
    MockHttpClient,
    Mode,
    ReadinessState,
    Run,
    RunState,
    TransitionPatch,
    TransitionRejection,
    WeddingSnapshot,
    fetch_flight,
    merge_inbox_entries,
    message,
    project,
    transition,
)

IST = timezone(timedelta(hours=5, minutes=30))


def _r5_snapshot() -> WeddingSnapshot:
    now = datetime(2026, 12, 19, 4, 45, tzinfo=IST)
    return WeddingSnapshot(
        wedding_id="101",
        timezone="Asia/Kolkata",
        revision=5,
        coordinator_contact="+91-98000-00101",
        last_sync_at=now,
        is_mock=True,
        groups={
            "G1": Group(
                group_id="G1",
                family_name="Sharma",
                arrival_id="T2",
                origin_meeting_point="Gate 2",
                destination="Hotel",
                people=2,
                bags=1,
                assistance_needs=False,
                priority=True,
                max_wait_min=20,
                predicted_readiness=datetime(2026, 12, 19, 5, 5, tzinfo=IST),
                assigned_run_id="R1",
            ),
            "G2": Group(
                group_id="G2",
                family_name="Mehta",
                arrival_id="T1",
                origin_meeting_point="Gate 4",
                destination="Hotel",
                people=2,
                bags=2,
                assistance_needs=False,
                priority=False,
                max_wait_min=30,
                predicted_readiness=datetime(2026, 12, 19, 5, 10, tzinfo=IST),
                assigned_run_id="R2",
            ),
        },
        cabs={
            "Cab 01": Cab("Cab 01", "D1", "White Innova", "DL-01-BD-0101", 4, 4),
            "Cab 02": Cab("Cab 02", "D2", "Innova Crysta", "DL-01-BD-0202", 7, 5),
        },
        runs={
            "R1": Run(
                run_id="R1",
                cab_id="Cab 01",
                driver_id="D1",
                origin="NDLS · Gate 2",
                destination="Hotel",
                departure=datetime(2026, 12, 19, 5, 15, tzinfo=IST),
                expected_finish=datetime(2026, 12, 19, 5, 45, tzinfo=IST),
                turnaround_min=15,
                group_ids=("G1",),
                commitment=CommitmentLevel.CONFIRMED,
                state=RunState.CONFIRMED,
                version=2,
            ),
            "R2": Run(
                run_id="R2",
                cab_id="Cab 02",
                driver_id="D2",
                origin="NDLS · Gate 4",
                destination="Hotel",
                departure=datetime(2026, 12, 19, 6, 5, tzinfo=IST),
                expected_finish=datetime(2026, 12, 19, 6, 35, tzinfo=IST),
                turnaround_min=15,
                group_ids=("G2",),
                commitment=CommitmentLevel.SOFT,
                state=RunState.ASSIGNED,
                version=1,
            ),
        },
    )


def test_aviationstack_local_wall_clock_plus_00_normalized_to_arrival_timezone():
    clock = FrozenClock(datetime(2026, 12, 18, 20, 40, tzinfo=IST))
    probe_6e246 = {
        "data": [
            {
                "flight_date": "2026-12-19",
                "flight_status": "scheduled",
                "arrival": {
                    "iata": "DEL",
                    "timezone": "Asia/Kolkata",
                    "terminal": "T1",
                    "baggage": "B4",
                    "delay": None,
                    "scheduled": "2026-12-19T05:30:00+00:00",
                    "estimated": None,
                    "actual": None,
                },
                "flight": {"iata": "6E246", "number": "246", "codeshared": None},
            }
        ]
    }
    res = fetch_flight(
        ArrivalQuery("101", "F1", Mode.FLIGHT, "6E246", "2026-12-19", "DEL"),
        MockHttpClient([HttpResponse(200, probe_6e246)]),
        clock=clock,
    )
    assert res.ok is True and res.observation is not None
    assert res.observation.scheduled_at == datetime(2026, 12, 19, 5, 30, tzinfo=IST)
    assert res.observation.raw_provenance["timezoneNormalizedFrom"] == "arrival.timezone"
    assert res.observation.baggage_ready is False


def test_role_isolation_and_zero_cross_family_leakage():
    snap = _r5_snapshot()
    d1 = ActorContext("D1", "DRIVER", "101")
    g1 = ActorContext("USR-G1", "GUEST", "101", group_id="G1")
    coord = ActorContext("COORD-1", "COORDINATOR", "101")

    # Driver 1 cannot act on Driver 2's run
    cross_drv = transition(
        snap,
        d1,
        DriverCommand("R2", "CONFIRM", expected_revision=5, run_version=1, idempotency_key="x1"),
    )
    assert isinstance(cross_drv, TransitionRejection) and cross_drv.status_code == 403

    # Guest cannot perform driver actions; Driver cannot perform coordinator ack/handoff
    guest_act = transition(
        snap,
        g1,
        DriverCommand("R1", "START_JOURNEY", expected_revision=5, run_version=2, idempotency_key="x2"),
    )
    assert isinstance(guest_act, TransitionRejection) and guest_act.status_code == 403

    drv_ack = transition(
        snap,
        d1,
        DriverCommand("R1", "ACKNOWLEDGE_ISSUE", expected_revision=5, run_version=2, idempotency_key="x3"),
    )
    assert isinstance(drv_ack, TransitionRejection) and drv_ack.status_code == 403

    # Guest G1 projection & message never leak G2's name, ID, cab, or gate
    g1_proj = project(snap, g1)
    assert isinstance(g1_proj, GuestProjection)
    serialized_proj = json.dumps(asdict(g1_proj), default=str)
    for forbidden_str in ("Mehta", "G2", "Gate 4", "Cab 02", "Innova Crysta", "D2"):
        assert forbidden_str not in serialized_proj

    diff = {
        "weddingId": "101",
        "revision": 6,
        "changeKind": "UPDATE",
        "committed": True,
        "guestUpdates": {
            "G1": {"messageKey": "guest.status.wait_indoors"},
            "G2": {"messageKey": "guest.status.approach_meeting_point", "meetingPoint": "Gate 4"},
        },
    }
    g1_msg = message(diff, g1)
    assert g1_msg is not None
    serialized_msg = json.dumps(asdict(g1_msg))
    assert "Gate 4" not in serialized_msg
    assert "G2" not in serialized_msg
    assert coord.role == "COORDINATOR"


def test_both_write_orders_race_protection():
    snap = _r5_snapshot()
    d1 = ActorContext("D1", "DRIVER", "101")
    coord = ActorContext("COORD-1", "COORDINATOR", "101")

    # Order 1: Driver commits START_JOURNEY -> EN_ROUTE first -> planner reassignment rejected
    start_patch = transition(
        snap,
        d1,
        DriverCommand("R1", "START_JOURNEY", expected_revision=5, run_version=2, idempotency_key="race-d1"),
    )
    assert isinstance(start_patch, TransitionPatch)
    assert start_patch.run.state == RunState.EN_ROUTE
    assert start_patch.run.commitment == CommitmentLevel.LOCKED

    snap_locked = WeddingSnapshot(
        wedding_id="101",
        timezone="Asia/Kolkata",
        revision=start_patch.new_revision,
        groups=snap.groups,
        cabs=snap.cabs,
        runs={**snap.runs, "R1": start_patch.run},
    )
    blocked_reassign = transition(
        snap_locked,
        coord,
        DriverCommand(
            "R1",
            "REASSIGN_GROUPS",
            expected_revision=start_patch.new_revision,
            run_version=start_patch.run.version,
            idempotency_key="race-p1",
            removed_group_ids=("G1",),
        ),
    )
    assert isinstance(blocked_reassign, TransitionRejection)
    assert blocked_reassign.code == "ONBOARD_PASSENGERS_PROTECTED"

    # Order 2: Planner bumps revision/run_version first -> driver stale write gets 409
    bumped_run = Run(
        run_id="R1",
        cab_id="Cab 01",
        driver_id="D1",
        origin="NDLS · Gate 4",
        destination="Hotel",
        departure=snap.runs["R1"].departure,
        expected_finish=snap.runs["R1"].expected_finish,
        turnaround_min=15,
        group_ids=("G1",),
        commitment=CommitmentLevel.CONFIRMED,
        state=RunState.CONFIRMED,
        version=3,
    )
    snap_bumped = WeddingSnapshot(
        wedding_id="101",
        timezone="Asia/Kolkata",
        revision=6,
        groups=snap.groups,
        cabs=snap.cabs,
        runs={"R1": bumped_run},
    )
    stale_drv = transition(
        snap_bumped,
        d1,
        DriverCommand("R1", "START_JOURNEY", expected_revision=5, run_version=2, idempotency_key="race-d2"),
    )
    assert isinstance(stale_drv, TransitionRejection)
    assert stale_drv.status_code == 409
    assert stale_drv.code == "STALE_VERSION"
    assert stale_drv.current_revision == 6


def test_driver_issue_ack_handoff_and_pooled_idempotency():
    snap = _r5_snapshot()
    d1 = ActorContext("D1", "DRIVER", "101")
    coord = ActorContext("COORD-1", "COORDINATOR", "101")
    idem: dict = {}

    # Move R1 to PICKED_UP with G1 boarded
    picked_run = Run(
        run_id="R1",
        cab_id="Cab 01",
        driver_id="D1",
        origin="NDLS · Gate 2",
        destination="Hotel",
        departure=snap.runs["R1"].departure,
        expected_finish=snap.runs["R1"].expected_finish,
        turnaround_min=15,
        group_ids=("G1",),
        commitment=CommitmentLevel.LOCKED,
        state=RunState.PICKED_UP,
        version=5,
        boarded_group_ids=("G1",),
    )
    snap_p = WeddingSnapshot("101", "Asia/Kolkata", 8, snap.groups, snap.cabs, {"R1": picked_run})

    # REPORT_ISSUE with structured IssueKind.BREAKDOWN
    issue_patch = transition(
        snap_p,
        d1,
        DriverCommand(
            "R1",
            "REPORT_ISSUE",
            expected_revision=8,
            run_version=5,
            idempotency_key="iss-r5-1",
            issue_kind=IssueKind.BREAKDOWN,
            issue_reason="Engine overheating near outer ring road",
            reported_at=datetime(2026, 12, 19, 5, 25, tzinfo=IST),
        ),
        idempotency_store=idem,
    )
    assert isinstance(issue_patch, TransitionPatch)
    assert issue_patch.run.issue_kind == IssueKind.BREAKDOWN
    assert issue_patch.run.issue_status == "PENDING_COORDINATOR_ACK"

    # Reusing same idempotency key with DIFFERENT payload -> 409 IDEMPOTENCY_CONFLICT
    idem_conflict = transition(
        snap_p,
        d1,
        DriverCommand(
            "R1",
            "REPORT_ISSUE",
            expected_revision=8,
            run_version=5,
            idempotency_key="iss-r5-1",
            issue_kind=IssueKind.TRAFFIC_BLOCK,
            issue_reason="Different payload",
        ),
        idempotency_store=idem,
    )
    assert isinstance(idem_conflict, TransitionRejection) and idem_conflict.status_code == 409

    # COMPLETE blocked with ISSUE_REQUIRES_COORDINATOR_ACK
    snap_iss = WeddingSnapshot("101", "Asia/Kolkata", issue_patch.new_revision, snap.groups, snap.cabs, {"R1": issue_patch.run})
    blocked_cmp = transition(
        snap_iss,
        d1,
        DriverCommand("R1", "COMPLETE", expected_revision=9, run_version=6, idempotency_key="cmp-blk"),
    )
    assert isinstance(blocked_cmp, TransitionRejection)
    assert blocked_cmp.code == "ISSUE_REQUIRES_COORDINATOR_ACK"

    # Coordinator records documented handoff to Cab 02 / R2 -> unlocks COMPLETE
    handoff_patch = transition(
        snap_iss,
        coord,
        DriverCommand(
            "R1",
            "RECORD_HANDOFF",
            expected_revision=9,
            run_version=6,
            idempotency_key="ho-1",
            target_run_id="R2",
            target_cab_id="Cab 02",
            handoff_note="Transferred Sharma safely to Cab 02 at Gate 2",
        ),
    )
    assert isinstance(handoff_patch, TransitionPatch)
    assert handoff_patch.run.issue_status == "HANDED_OFF"
    assert handoff_patch.run.handoff_target_cab_id == "Cab 02"

    # DriverProjection carries issue & handoff details
    snap_ho = WeddingSnapshot("101", "Asia/Kolkata", handoff_patch.new_revision, snap.groups, snap.cabs, {"R1": handoff_patch.run})
    d_proj = project(snap_ho, d1)
    assert isinstance(d_proj, DriverProjection)
    assert d_proj.issue_status == "HANDED_OFF"
    assert d_proj.handoff_target_cab_id == "Cab 02"

    done = transition(
        snap_ho,
        d1,
        DriverCommand("R1", "COMPLETE", expected_revision=10, run_version=7, idempotency_key="cmp-ok"),
    )
    assert isinstance(done, TransitionPatch) and done.run.state == RunState.COMPLETED


def test_inbox_dedup_stale_rejection_reassignment_suppression_and_rejected_plan():
    g1 = ActorContext("USR-G1", "GUEST", "101", group_id="G1")

    # Rejected / uncommitted plan emits None
    rejected_msg = message(
        {"weddingId": "101", "revision": 9, "changeKind": "REASSIGNED", "committed": False},
        g1,
    )
    assert rejected_msg is None

    m_rev2 = message(
        {
            "weddingId": "101",
            "revision": 2,
            "changeKind": "DRIVER_ARRIVED",
            "committed": True,
            "guestUpdates": {
                "G1": {
                    "messageKey": "guest.status.approach_meeting_point",
                    "meetingPoint": "Gate 2",
                    "vehicleLabel": "White Innova",
                    "registration": "DL-01-BD-0101",
                    "approachInstruction": True,
                }
            },
        },
        g1,
    )
    m_rev1_delayed = message(
        {
            "weddingId": "101",
            "revision": 1,
            "changeKind": "ASSIGNED",
            "committed": True,
            "guestUpdates": {"G1": {"messageKey": "guest.status.wait_indoors"}},
        },
        g1,
    )
    m_rev4_reassign = message(
        {
            "weddingId": "101",
            "revision": 4,
            "changeKind": "REASSIGNED",
            "committed": True,
            "guestUpdates": {"G1": {"messageKey": "guest.status.reassigned"}},
        },
        g1,
    )

    # Duplicate delivery of rev 2 + delayed rev 1 ignored + rev 4 suppresses rev 2 approachInstruction
    merged = merge_inbox_entries([m_rev2], [m_rev2, m_rev1_delayed, m_rev4_reassign], limit=1)
    assert merged["revision"] == 4
    assert len(merged["items"]) == 1
    assert merged["items"][0].revision == 4
    assert merged["nextCursor"] == "1"

    page2 = merge_inbox_entries([m_rev2], [m_rev2, m_rev1_delayed, m_rev4_reassign], cursor=merged["nextCursor"], limit=5)
    assert len(page2["items"]) == 1
    assert page2["items"][0].revision == 2
    assert page2["items"][0].suppressed is True
    assert page2["items"][0].payload["approachInstruction"] is False
    assert page2["items"][0].payload["meetingPoint"] is None


def test_aviationstack_live_updated_stays_utc_while_arrival_converts_local_tz():
    from operations import FrozenClock, HttpResponse, MockHttpClient, fetch_flight
    from operations.models import ArrivalQuery, Mode

    clock = FrozenClock(datetime(2026, 12, 19, 0, 20, tzinfo=timezone.utc))
    payload = {
        "data": [
            {
                "flight_date": "2026-12-19",
                "flight_status": "active",
                "arrival": {
                    "iata": "DEL",
                    "timezone": "Asia/Kolkata",
                    "scheduled": "2026-12-19T05:30:00+00:00",
                    "estimated": "2026-12-19T05:50:00+00:00",
                    "actual": None,
                },
                "flight": {"iata": "6E246", "number": "246", "codeshared": None},
                "live": {"updated": "2026-12-19T00:15:00+00:00"},
            }
        ]
    }
    res = fetch_flight(
        ArrivalQuery("101", "F-LIVE", Mode.FLIGHT, "6E246", "2026-12-19", "DEL"),
        MockHttpClient([HttpResponse(status_code=200, body=payload)]),
        clock=clock,
    )
    assert res.ok and res.observation is not None
    # live.updated remains UTC (+00:00), whereas arrival.scheduled/estimated normalize to +05:30
    assert res.observation.observed_at is not None
    assert res.observation.observed_at.utcoffset() == timedelta(0)
    assert res.observation.scheduled_at is not None
    assert res.observation.scheduled_at.utcoffset() == IST.utcoffset(None)
    assert res.observation.estimated_at is not None
    assert res.observation.estimated_at.hour == 5
    assert res.observation.estimated_at.utcoffset() == IST.utcoffset(None)


def test_railradar_url_encoding_and_full_exception_taxonomy():
    from operations import FrozenClock, HttpResponse, fetch_train
    from operations.models import ArrivalQuery, ArrivalStatus, Mode

    seen_urls: list[str] = []

    class CapturingClient:
        def __init__(self, exc_type: str):
            self.exc_type = exc_type

        def get(self, url, *, headers=None, params=None, timeout_s=3.0):
            seen_urls.append(url)
            return HttpResponse(
                status_code=200,
                body={
                    "success": True,
                    "data": {
                        "trainNumber": "7-SPL 1/A",
                        "originServiceDate": "2026-12-19",
                        "stationCode": "NDLS",
                        "scheduledAt": "2026-12-19T05:00:00+05:30",
                        "exceptions": [{"type": self.exc_type, "reason": "Winter disruption"}],
                    },
                },
            )

    expected = {
        "cancelled": ArrivalStatus.CANCELLED,
        "rescheduled": ArrivalStatus.RESCHEDULED,
        "diverted": ArrivalStatus.DIVERTED,
        "partially_cancelled": ArrivalStatus.CANCELLED,
        "partial_source": ArrivalStatus.CANCELLED,
        "partial_destination": ArrivalStatus.CANCELLED,
        "skipped_stop": ArrivalStatus.SKIPPED_STOP,
    }
    clock = FrozenClock(datetime(2026, 12, 19, 4, 0, tzinfo=IST))
    for exc_type, want_status in expected.items():
        res = fetch_train(
            ArrivalQuery("101", f"T-{exc_type}", Mode.TRAIN, "7-SPL 1/A", "2026-12-19", "NDLS"),
            CapturingClient(exc_type),
            clock=clock,
        )
        assert res.ok and res.observation is not None
        assert res.observation.status == want_status
    assert seen_urls[0].endswith("/v1/trains/7-SPL%201%2FA/live")


def test_normalize_widens_window_with_weather_uncertainty_min():
    from operations import FreshnessPolicy, FrozenClock, normalize
    from operations.models import ArrivalObservation, ArrivalStatus, Mode

    obs = ArrivalObservation(
        arrival_id="T1",
        mode=Mode.TRAIN,
        source="RAILRADAR",
        service_number="12301",
        service_date="2026-12-19",
        destination="NDLS",
        scheduled_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
        estimated_at=datetime(2026, 12, 19, 5, 20, tzinfo=IST),
        actual_at=None,
        status=ArrivalStatus.DELAYED,
        observed_at=datetime(2026, 12, 19, 4, 52, tzinfo=IST),
        received_at=datetime(2026, 12, 19, 5, 0, tzinfo=IST),
    )
    policy = FreshnessPolicy(u_base_min=5.0, alpha_age=0.25, beta_fog=0.0, fog_severity=0.0)
    clock = FrozenClock(datetime(2026, 12, 19, 5, 0, tzinfo=IST))  # age = 8 min

    base = normalize(obs, None, policy, clock=clock)
    foggy = normalize(obs, None, policy, clock=clock, weather_uncertainty_min=12.0)
    assert base.readiness is not None and foggy.readiness is not None
    assert base.readiness.window.uncertainty_min == 7.0
    assert foggy.readiness.window.uncertainty_min == 19.0
    assert foggy.readiness.window.earliest < base.readiness.window.earliest
    assert foggy.readiness.window.latest > base.readiness.window.latest
