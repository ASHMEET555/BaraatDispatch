"""Allowlisted, role-scoped projections and recipient notifications."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any, Iterable

from .models import (
    ActorContext,
    Clock,
    DriverProjection,
    GuestProjection,
    ReadinessState,
    RecipientMessage,
    Run,
    RunState,
    SystemClock,
    WeddingSnapshot,
)


_NEXT_ACTION_MAP: dict[RunState, str | None] = {
    RunState.ASSIGNED: "CONFIRM",
    RunState.CONFIRMED: "START_JOURNEY",
    RunState.EN_ROUTE: "ARRIVE",
    RunState.ARRIVED: "PICK_UP",
    RunState.PICKED_UP: "COMPLETE",
    RunState.COMPLETED: None,
    RunState.AVAILABLE: None,
    RunState.UNAVAILABLE: None,
}


def _select_active_driver_run(snapshot: WeddingSnapshot, driver_id: str) -> Run | None:
    runs = [r for r in snapshot.runs.values() if r.driver_id == driver_id]
    active = [r for r in runs if r.state != RunState.COMPLETED]
    if active:
        active.sort(key=lambda r: r.departure)
        return active[0]
    if runs:
        runs.sort(key=lambda r: r.departure, reverse=True)
        return runs[0]
    return None


def project(
    snapshot: WeddingSnapshot,
    actor: ActorContext,
    *,
    clock: Clock | None = None,
    stale_after_min: int = 30,
) -> DriverProjection | GuestProjection:
    """Return strictly allowlisted fields for the authenticated driver or guest."""
    if actor.wedding_id != snapshot.wedding_id:
        raise PermissionError("Actor does not belong to this wedding.")

    clk = clock or SystemClock()
    now = clk.now()

    if actor.role == "DRIVER":
        run = _select_active_driver_run(snapshot, actor.actor_id)
        if run is None:
            return DriverProjection(
                wedding_id=snapshot.wedding_id,
                revision=snapshot.revision,
                run_id=None,
                run_version=None,
                state=None,
                meeting_point=None,
                departure=None,
                total_people=0,
                total_bags=0,
                groups=(),
                next_legal_action=None,
                last_sync_at=snapshot.last_sync_at,
                is_mock=snapshot.is_mock,
            )

        group_cards: list[dict[str, Any]] = []
        total_people = 0
        total_bags = 0
        for gid in run.group_ids:
            grp = snapshot.groups.get(gid)
            if grp is None:
                continue
            total_people += grp.people
            total_bags += grp.bags
            group_cards.append(
                {
                    "groupId": grp.group_id,
                    "familyName": grp.family_name,
                    "people": grp.people,
                    "bags": grp.bags,
                    "assistanceNeeds": grp.assistance_needs,
                    "meetingPoint": grp.origin_meeting_point,
                    "boarded": gid in run.boarded_group_ids,
                    "noShow": gid in run.resolved_no_show_group_ids,
                }
            )

        next_action = _NEXT_ACTION_MAP.get(run.state)
        if run.state == RunState.ARRIVED and len(run.group_ids) > 1:
            unresolved = set(run.group_ids) - set(run.boarded_group_ids) - set(
                run.resolved_no_show_group_ids
            )
            if unresolved:
                next_action = "BOARD_GROUP"

        return DriverProjection(
            wedding_id=snapshot.wedding_id,
            revision=snapshot.revision,
            run_id=run.run_id,
            run_version=run.version,
            state=run.state,
            meeting_point=run.meeting_point_confirmed or run.origin,
            departure=run.departure,
            total_people=total_people,
            total_bags=total_bags,
            groups=tuple(group_cards),
            next_legal_action=next_action,
            last_sync_at=snapshot.last_sync_at,
            coordinator_ack_required=run.coordinator_ack_required,
            issue_kind=run.issue_kind.value if run.issue_kind else None,
            issue_status=run.issue_status,
            issue_reported=run.issue_reported,
            handoff_note=run.handoff_note,
            handoff_target_run_id=run.handoff_target_run_id,
            handoff_target_cab_id=run.handoff_target_cab_id,
            issue_reported_at=run.issue_reported_at,
            is_mock=snapshot.is_mock,
        )

    if actor.role == "GUEST":
        if not actor.group_id or actor.group_id not in snapshot.groups:
            raise PermissionError("Guest group not accessible.")
        grp = snapshot.groups[actor.group_id]
        run = snapshot.runs.get(grp.assigned_run_id) if grp.assigned_run_id else None
        cab = snapshot.cabs.get(run.cab_id) if run else None

        stale_feed = False
        if snapshot.last_sync_at is not None:
            age_min = (now - snapshot.last_sync_at).total_seconds() / 60.0
            stale_feed = age_min >= stale_after_min

        # Approach instruction ONLY when the current driver has confirmed arrival at THIS group's meeting point
        driver_arrived_here = (
            run is not None
            and run.state == RunState.ARRIVED
            and run.meeting_point_confirmed == grp.origin_meeting_point
        )

        eta_minutes: int | None = None
        if run is not None:
            eta_minutes = max(0, int((run.departure - now).total_seconds() // 60))

        if grp.readiness_state == ReadinessState.PICKED_UP:
            message_key = "guest.status.picked_up"
        elif driver_arrived_here:
            message_key = "guest.status.approach_meeting_point"
        elif run is not None:
            message_key = "guest.status.wait_indoors"
        else:
            message_key = "guest.status.awaiting_assignment"

        return GuestProjection(
            wedding_id=snapshot.wedding_id,
            revision=snapshot.revision,
            group_id=grp.group_id,
            family_name=grp.family_name,
            readiness_state=(
                ReadinessState.VEHICLE_AT_MEETING_POINT
                if driver_arrived_here
                else grp.readiness_state
            ),
            approach_instruction=driver_arrived_here,
            meeting_point=grp.origin_meeting_point if driver_arrived_here else None,
            vehicle_label=cab.vehicle_label if cab else None,
            registration=cab.registration if cab else None,
            driver_name=run.driver_id if run else None,
            eta_minutes=eta_minutes,
            stale_feed=stale_feed,
            coordinator_contact=snapshot.coordinator_contact,
            last_sync_at=snapshot.last_sync_at,
            message_key=message_key,
            is_mock=snapshot.is_mock,
        )

    raise PermissionError(f"Unsupported projection role: {actor.role}")


def message(committed_diff: dict[str, Any], recipient: ActorContext) -> RecipientMessage | None:
    """Build a recipient-scoped inbox message; never emit for uncommitted/rejected plans."""
    if committed_diff.get("committed") is False:
        return None

    revision = int(committed_diff.get("revision", 0))
    change_kind = str(committed_diff.get("changeKind", "UPDATE"))
    wedding_id = str(committed_diff.get("weddingId", recipient.wedding_id))
    reassigned_from = committed_diff.get("supersededForRecipientIds", ())
    recipient_scope = (
        recipient.group_id
        if (recipient.role == "GUEST" and recipient.group_id)
        else recipient.actor_id
    )

    suppressed = (
        recipient.actor_id in reassigned_from
        or (recipient.group_id is not None and recipient.group_id in reassigned_from)
        or bool(committed_diff.get("staleInstruction", False))
    )

    if recipient.role == "GUEST":
        group_payload = committed_diff.get("guestUpdates", {}).get(recipient.group_id, {})
        msg_key = str(group_payload.get("messageKey", "guest.status.wait_indoors"))
        safe_payload = {
            "groupId": recipient.group_id,
            "meetingPoint": None if suppressed else group_payload.get("meetingPoint"),
            "vehicleLabel": None if suppressed else group_payload.get("vehicleLabel"),
            "registration": None if suppressed else group_payload.get("registration"),
            "approachInstruction": False
            if suppressed
            else bool(group_payload.get("approachInstruction", False)),
        }
    else:
        driver_payload = committed_diff.get("driverUpdates", {}).get(recipient.actor_id, {})
        msg_key = str(driver_payload.get("messageKey", "driver.status.updated"))
        safe_payload = {
            "runId": driver_payload.get("runId"),
            "state": driver_payload.get("state"),
            "meetingPoint": driver_payload.get("meetingPoint"),
        }

    return RecipientMessage(
        logical_message_id=f"{wedding_id}:rev{revision}:{recipient_scope}:{change_kind}",
        recipient_id=recipient_scope,
        role=recipient.role,
        revision=revision,
        change_kind=change_kind,
        message_key=msg_key,
        payload=safe_payload,
        suppressed=suppressed,
    )


_REASSIGNMENT_KINDS = {"REASSIGNED", "DRIVER_REASSIGNED", "GATE_UPDATED", "CANCELLED"}


def merge_inbox_entries(
    existing: Iterable[RecipientMessage | None],
    incoming: Iterable[RecipientMessage | None],
    *,
    cursor: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Deduplicate, suppress older/reassigned entries, and paginate recipient inbox."""
    by_id: dict[str, RecipientMessage] = {}
    max_rev_by_recipient: dict[str, int] = {}

    for entry in existing:
        if entry is None:
            continue
        by_id[entry.logical_message_id] = entry
        prev_max = max_rev_by_recipient.get(entry.recipient_id, -1)
        if entry.revision > prev_max:
            max_rev_by_recipient[entry.recipient_id] = entry.revision

    for entry in incoming:
        if entry is None:
            continue
        if entry.logical_message_id in by_id:
            # Duplicate stream delivery collapses to one entry
            continue
        curr_max = max_rev_by_recipient.get(entry.recipient_id, -1)
        if entry.revision < curr_max:
            # Delayed older revision never overwrites or resurfaces above newer state
            continue
        by_id[entry.logical_message_id] = entry
        max_rev_by_recipient[entry.recipient_id] = entry.revision

    # Suppress earlier approach instructions if a newer reassignment/cancellation exists
    latest_reassign_rev: dict[str, int] = {}
    for entry in by_id.values():
        if entry.change_kind.upper() in _REASSIGNMENT_KINDS:
            prev = latest_reassign_rev.get(entry.recipient_id, -1)
            if entry.revision > prev:
                latest_reassign_rev[entry.recipient_id] = entry.revision

    final_items: list[RecipientMessage] = []
    for entry in by_id.values():
        reassign_rev = latest_reassign_rev.get(entry.recipient_id, -1)
        if entry.role == "GUEST" and entry.revision < reassign_rev:
            scrubbed = {
                **entry.payload,
                "meetingPoint": None,
                "vehicleLabel": None,
                "registration": None,
                "approachInstruction": False,
            }
            final_items.append(replace(entry, suppressed=True, payload=scrubbed))
        else:
            final_items.append(entry)

    final_items.sort(key=lambda e: (-e.revision, e.logical_message_id))

    offset = 0
    if cursor is not None:
        try:
            offset = max(0, int(cursor))
        except ValueError:
            offset = 0

    page_size = max(1, limit)
    page = final_items[offset : offset + page_size]
    next_cursor = str(offset + page_size) if (offset + page_size) < len(final_items) else None
    latest_revision = max((e.revision for e in final_items), default=0)
    return {
        "items": page,
        "nextCursor": next_cursor,
        "revision": latest_revision,
    }
