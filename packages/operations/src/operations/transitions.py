"""Driver state machine transition rules, roster protection, and idempotency checks."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from .models import (
    ActorContext,
    CommitmentLevel,
    DriverCommand,
    IssueKind,
    ReadinessState,
    Run,
    RunState,
    TransitionPatch,
    TransitionRejection,
    WeddingSnapshot,
)


def _command_fingerprint(command: DriverCommand) -> str:
    payload = {
        "run_id": command.run_id,
        "action": command.action,
        "group_id": command.group_id,
        "meeting_point": command.meeting_point,
        "issue_reason": command.issue_reason,
        "issue_kind": command.issue_kind.value
        if isinstance(command.issue_kind, IssueKind)
        else command.issue_kind,
        "handoff_note": command.handoff_note,
        "target_run_id": command.target_run_id,
        "target_cab_id": command.target_cab_id,
        "removed_group_ids": list(command.removed_group_ids),
    }
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def transition(
    snapshot: WeddingSnapshot,
    actor: ActorContext,
    command: DriverCommand,
    *,
    idempotency_store: dict[str, tuple[str, TransitionPatch]] | None = None,
) -> TransitionPatch | TransitionRejection:
    """Validate and compute a driver state transition patch or typed rejection."""
    if actor.wedding_id != snapshot.wedding_id:
        return TransitionRejection(
            status_code=403,
            code="FORBIDDEN_TENANT",
            message="Actor does not belong to this wedding.",
        )

    action = command.action.upper()
    coordinator_actions = {"ACKNOWLEDGE_ISSUE", "RECORD_HANDOFF", "REASSIGN_GROUPS"}
    if action in coordinator_actions:
        if actor.role != "COORDINATOR":
            return TransitionRejection(
                status_code=403,
                code="FORBIDDEN_ROLE",
                message="Only coordinators can perform coordinator issue/handoff actions.",
            )
    elif actor.role != "DRIVER":
        return TransitionRejection(
            status_code=403,
            code="FORBIDDEN_ROLE",
            message="Only assigned drivers can perform run actions.",
        )

    run = snapshot.runs.get(command.run_id)
    if run is None:
        return TransitionRejection(
            status_code=404,
            code="RUN_NOT_FOUND",
            message="Run not found.",
        )

    if actor.role == "DRIVER" and run.driver_id != actor.actor_id:
        return TransitionRejection(
            status_code=403,
            code="FORBIDDEN_DRIVER",
            message="Run is assigned to a different driver.",
        )

    # Idempotency check
    fingerprint = _command_fingerprint(command)
    if idempotency_store is not None and command.idempotency_key in idempotency_store:
        prev_fp, prev_patch = idempotency_store[command.idempotency_key]
        if prev_fp != fingerprint:
            return TransitionRejection(
                status_code=409,
                code="IDEMPOTENCY_CONFLICT",
                message="Idempotency key reused with a different payload.",
                current_revision=snapshot.revision,
            )
        return replace(prev_patch, idempotent_replay=True)

    # Optimistic concurrency checks
    if command.expected_revision != snapshot.revision or command.run_version != run.version:
        return TransitionRejection(
            status_code=409,
            code="STALE_VERSION",
            message="Schedule or run has changed. Refresh before retrying.",
            retryable=False,
            current_revision=snapshot.revision,
        )

    action = command.action.upper()
    changed_groups: dict[str, ReadinessState] = {}
    new_run: Run
    requires_ack = False
    documented_handoff: dict[str, Any] | None = None

    if action == "CONFIRM":
        if run.state != RunState.ASSIGNED:
            return _invalid_state(run, action, snapshot.revision)
        new_run = replace(
            run,
            state=RunState.CONFIRMED,
            commitment=CommitmentLevel.CONFIRMED,
            version=run.version + 1,
        )

    elif action == "START_JOURNEY":
        if run.state != RunState.CONFIRMED:
            return _invalid_state(run, action, snapshot.revision)
        new_run = replace(
            run,
            state=RunState.EN_ROUTE,
            commitment=CommitmentLevel.LOCKED,
            version=run.version + 1,
        )

    elif action == "ARRIVE":
        if run.state != RunState.EN_ROUTE:
            return _invalid_state(run, action, snapshot.revision)
        meeting_point = command.meeting_point or run.origin
        new_run = replace(
            run,
            state=RunState.ARRIVED,
            commitment=CommitmentLevel.LOCKED,
            meeting_point_confirmed=meeting_point,
            version=run.version + 1,
        )
        for gid in run.group_ids:
            grp = snapshot.groups.get(gid)
            if grp and grp.origin_meeting_point == meeting_point:
                changed_groups[gid] = ReadinessState.VEHICLE_AT_MEETING_POINT

    elif action == "BOARD_GROUP":
        if run.state != RunState.ARRIVED:
            return _invalid_state(run, action, snapshot.revision)
        if not command.group_id or command.group_id not in run.group_ids:
            return TransitionRejection(
                status_code=422,
                code="INVALID_GROUP",
                message="Group is not part of this run.",
                current_revision=snapshot.revision,
            )
        if command.group_id in run.boarded_group_ids:
            return TransitionRejection(
                status_code=422,
                code="ALREADY_BOARDED",
                message="Group is already boarded.",
                current_revision=snapshot.revision,
            )
        boarded = tuple(dict.fromkeys((*run.boarded_group_ids, command.group_id)))
        changed_groups[command.group_id] = ReadinessState.PICKED_UP
        all_resolved = set(boarded) | set(run.resolved_no_show_group_ids) == set(run.group_ids)
        next_state = RunState.PICKED_UP if all_resolved else RunState.ARRIVED
        new_run = replace(
            run,
            state=next_state,
            boarded_group_ids=boarded,
            version=run.version + 1,
        )

    elif action == "MARK_NO_SHOW":
        if run.state != RunState.ARRIVED:
            return _invalid_state(run, action, snapshot.revision)
        if not command.group_id or command.group_id not in run.group_ids:
            return TransitionRejection(
                status_code=422,
                code="INVALID_GROUP",
                message="Group is not part of this run.",
                current_revision=snapshot.revision,
            )
        if command.group_id in run.boarded_group_ids:
            return TransitionRejection(
                status_code=422,
                code="ALREADY_BOARDED",
                message="Cannot mark boarded group as no-show.",
                current_revision=snapshot.revision,
            )
        resolved = tuple(dict.fromkeys((*run.resolved_no_show_group_ids, command.group_id)))
        all_resolved = set(run.boarded_group_ids) | set(resolved) == set(run.group_ids)
        next_state = RunState.PICKED_UP if all_resolved else RunState.ARRIVED
        new_run = replace(
            run,
            state=next_state,
            resolved_no_show_group_ids=resolved,
            coordinator_ack_required=True,
            version=run.version + 1,
        )
        requires_ack = True

    elif action == "PICK_UP":
        if run.state != RunState.ARRIVED:
            return _invalid_state(run, action, snapshot.revision)
        resolved = (
            set(run.boarded_group_ids)
            | set(run.resolved_no_show_group_ids)
            | set(run.handed_off_group_ids)
        )
        unresolved = sorted(set(run.group_ids) - resolved)
        if unresolved and len(run.group_ids) > 1:
            return TransitionRejection(
                status_code=422,
                code="UNRESOLVED_GROUPS",
                message=f"Pooled trips require per-group boarding or no-show resolution: {', '.join(unresolved)}.",
                current_revision=snapshot.revision,
                unresolved_group_ids=tuple(unresolved),
            )
        if unresolved:
            boarded = tuple(dict.fromkeys((*run.boarded_group_ids, *unresolved)))
            for gid in unresolved:
                changed_groups[gid] = ReadinessState.PICKED_UP
        else:
            boarded = run.boarded_group_ids
        new_run = replace(
            run,
            state=RunState.PICKED_UP,
            boarded_group_ids=boarded,
            version=run.version + 1,
        )

    elif action == "COMPLETE":
        if run.state != RunState.PICKED_UP:
            return _invalid_state(run, action, snapshot.revision)
        if run.issue_status == "PENDING_COORDINATOR_ACK":
            return TransitionRejection(
                status_code=422,
                code="ISSUE_REQUIRES_COORDINATOR_ACK",
                message="Active issue requires coordinator acknowledgment before completing.",
                current_revision=snapshot.revision,
            )
        if run.issue_reported is not None and run.coordinator_ack_required:
            return TransitionRejection(
                status_code=422,
                code="COORDINATOR_ACK_REQUIRED",
                message="Coordinator acknowledgment and documented handoff are required before closing.",
                current_revision=snapshot.revision,
            )
        resolved = (
            set(run.boarded_group_ids)
            | set(run.resolved_no_show_group_ids)
            | set(run.handed_off_group_ids)
        )
        unresolved = sorted(set(run.group_ids) - resolved)
        if unresolved:
            return TransitionRejection(
                status_code=422,
                code="UNRESOLVED_GROUPS",
                message=f"Every group must be boarded or resolved before completing the run: {', '.join(unresolved)}.",
                current_revision=snapshot.revision,
                unresolved_group_ids=tuple(unresolved),
            )
        new_run = replace(
            run,
            state=RunState.COMPLETED,
            version=run.version + 1,
        )

    elif action == "REPORT_ISSUE":
        if run.state in (RunState.COMPLETED, RunState.AVAILABLE, RunState.UNAVAILABLE):
            return _invalid_state(run, action, snapshot.revision)
        if command.removed_group_ids and any(
            gid in run.boarded_group_ids for gid in command.removed_group_ids
        ):
            return TransitionRejection(
                status_code=422,
                code="ONBOARD_PASSENGERS_PROTECTED",
                message="Cannot silently remove onboard passengers.",
                current_revision=snapshot.revision,
            )
        if command.issue_kind is None:
            parsed_kind = IssueKind.OTHER
        elif isinstance(command.issue_kind, IssueKind):
            parsed_kind = command.issue_kind
        else:
            try:
                parsed_kind = IssueKind(str(command.issue_kind).strip().upper())
            except ValueError:
                return TransitionRejection(
                    status_code=422,
                    code="INVALID_ISSUE_KIND",
                    message=f"Unsupported issue kind: {command.issue_kind}",
                    current_revision=snapshot.revision,
                )
        reason_text = (command.issue_reason or "").strip()
        if not reason_text and command.issue_kind is None:
            return TransitionRejection(
                status_code=422,
                code="MISSING_ISSUE_REASON",
                message="An issue reason or issue kind is required.",
                current_revision=snapshot.revision,
            )
        note_text = (command.handoff_note or reason_text or parsed_kind.value).strip()
        reported_ts = command.reported_at or datetime.now(timezone.utc)
        onboard = run.boarded_group_ids
        documented_handoff = {
            "runId": run.run_id,
            "state": run.state.value,
            "issueKind": parsed_kind.value,
            "issueStatus": "PENDING_COORDINATOR_ACK",
            "issueReason": reason_text or parsed_kind.value,
            "handoffNote": note_text,
            "reportedAt": reported_ts.isoformat(),
            "onboardGroupIds": onboard,
            "coordinatorAckRequired": True,
        }
        new_run = replace(
            run,
            issue_reported=reason_text or parsed_kind.value,
            issue_kind=parsed_kind,
            issue_status="PENDING_COORDINATOR_ACK",
            issue_reported_at=reported_ts,
            coordinator_ack_required=True,
            handoff_note=note_text,
            onboard_groups_at_issue=onboard,
            version=run.version + 1,
        )
        requires_ack = True

    elif action == "ACKNOWLEDGE_ISSUE":
        handoff_text = (command.handoff_note or run.handoff_note or "Acknowledged by coordinator").strip()
        documented_handoff = {
            "runId": run.run_id,
            "issueKind": run.issue_kind.value if run.issue_kind else None,
            "issueStatus": "ACKNOWLEDGED",
            "handoffNote": handoff_text,
            "onboardGroupIds": run.onboard_groups_at_issue,
            "coordinatorAckRequired": False,
        }
        new_run = replace(
            run,
            issue_status="ACKNOWLEDGED",
            coordinator_ack_required=False,
            handoff_note=handoff_text,
            version=run.version + 1,
        )

    elif action == "RECORD_HANDOFF":
        if run.issue_reported is None and run.issue_status is None:
            return TransitionRejection(
                status_code=422,
                code="NO_ACTIVE_ISSUE",
                message="Handoff requires an active reported issue.",
                current_revision=snapshot.revision,
            )
        if not (command.target_run_id or command.target_cab_id) or not (command.handoff_note and command.handoff_note.strip()):
            return TransitionRejection(
                status_code=422,
                code="MISSING_HANDOFF_DETAILS",
                message="Target replacement run/cab and explicit handoff note are required.",
                current_revision=snapshot.revision,
            )
        handoff_text = command.handoff_note.strip()
        handed_off = run.boarded_group_ids or run.group_ids
        documented_handoff = {
            "runId": run.run_id,
            "issueStatus": "HANDED_OFF",
            "targetRunId": command.target_run_id,
            "targetCabId": command.target_cab_id,
            "handoffNote": handoff_text,
            "handedOffGroupIds": handed_off,
            "coordinatorAckRequired": False,
        }
        new_run = replace(
            run,
            issue_status="HANDED_OFF",
            coordinator_ack_required=False,
            handoff_note=handoff_text,
            handed_off_group_ids=handed_off,
            handoff_target_run_id=command.target_run_id,
            handoff_target_cab_id=command.target_cab_id,
            version=run.version + 1,
        )

    elif action == "REASSIGN_GROUPS":
        # Active journeys (EN_ROUTE+) or locked rosters protect onboard/assigned passengers
        if (
            run.commitment == CommitmentLevel.LOCKED
            or run.state in (RunState.EN_ROUTE, RunState.ARRIVED, RunState.PICKED_UP)
            or any(gid in run.boarded_group_ids for gid in command.removed_group_ids)
        ):
            return TransitionRejection(
                status_code=422,
                code="ONBOARD_PASSENGERS_PROTECTED",
                message="Active or locked journey cannot silently reassign or remove passengers; record a coordinator handoff.",
                current_revision=snapshot.revision,
            )
        remaining = tuple(gid for gid in run.group_ids if gid not in set(command.removed_group_ids))
        new_run = replace(
            run,
            group_ids=remaining,
            version=run.version + 1,
        )

    else:
        return TransitionRejection(
            status_code=422,
            code="UNKNOWN_ACTION",
            message=f"Unsupported driver action: {command.action}",
            current_revision=snapshot.revision,
        )

    patch = TransitionPatch(
        accepted=True,
        new_revision=snapshot.revision + 1,
        run=new_run,
        changed_group_states=changed_groups,
        requires_coordinator_ack=requires_ack,
        documented_handoff=documented_handoff,
    )
    if idempotency_store is not None:
        idempotency_store[command.idempotency_key] = (fingerprint, patch)
    return patch


def _invalid_state(run: Run, action: str, revision: int) -> TransitionRejection:
    return TransitionRejection(
        status_code=422,
        code="INVALID_STATE_TRANSITION",
        message=f"Action {action} is not allowed from run state {run.state.value}.",
        current_revision=revision,
    )
