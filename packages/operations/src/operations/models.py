"""Pure Python domain models and clock interfaces for BaraatDispatch operations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Protocol


IST = timezone(timedelta(hours=5, minutes=30))


class Mode(str, Enum):
    TRAIN = "TRAIN"
    FLIGHT = "FLIGHT"


class ArrivalStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    ON_TIME = "ON_TIME"
    IN_FLIGHT = "IN_FLIGHT"
    DELAYED = "DELAYED"
    ARRIVED = "ARRIVED"
    CANCELLED = "CANCELLED"
    DIVERTED = "DIVERTED"
    RESCHEDULED = "RESCHEDULED"
    SKIPPED_STOP = "SKIPPED_STOP"
    INCIDENT = "INCIDENT"
    UNKNOWN = "UNKNOWN"


class FaultKind(str, Enum):
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    FORBIDDEN = "FORBIDDEN"
    CONFIG_OR_PLAN_RESTRICTED = "CONFIG_OR_PLAN_RESTRICTED"
    NO_RESULT = "NO_RESULT"
    TRAIN_NOT_RUNNING = "TRAIN_NOT_RUNNING"
    RATE_LIMIT = "RATE_LIMIT"
    NETWORK_FAILURE = "NETWORK_FAILURE"
    TIMEOUT = "TIMEOUT"
    SCHEMA_DRIFT = "SCHEMA_DRIFT"
    SERVER_ERROR = "SERVER_ERROR"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"


class RunState(str, Enum):
    AVAILABLE = "AVAILABLE"
    ASSIGNED = "ASSIGNED"
    CONFIRMED = "CONFIRMED"
    EN_ROUTE = "EN_ROUTE"
    ARRIVED = "ARRIVED"
    PICKED_UP = "PICKED_UP"
    COMPLETED = "COMPLETED"
    UNAVAILABLE = "UNAVAILABLE"


class CommitmentLevel(str, Enum):
    SOFT = "SOFT"
    CONFIRMED = "CONFIRMED"
    LOCKED = "LOCKED"


class ReadinessState(str, Enum):
    EXPECTED_ARRIVAL = "EXPECTED_ARRIVAL"
    ARRIVED_AT_STATION = "ARRIVED_AT_STATION"
    WAITING_INDOORS = "WAITING_INDOORS"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    VEHICLE_AT_MEETING_POINT = "VEHICLE_AT_MEETING_POINT"
    PICKED_UP = "PICKED_UP"


class IssueKind(str, Enum):
    BREAKDOWN = "BREAKDOWN"
    TRAFFIC_BLOCK = "TRAFFIC_BLOCK"
    WRONG_GATE = "WRONG_GATE"
    GUEST_DELAY = "GUEST_DELAY"
    ASSISTANCE_NEEDED = "ASSISTANCE_NEEDED"
    OTHER = "OTHER"


class Clock(Protocol):
    """Injectable clock interface for deterministic testing."""

    def now(self) -> datetime: ...


@dataclass(frozen=True)
class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


@dataclass
class FrozenClock:
    current: datetime

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs: Any) -> datetime:
        self.current = self.current + timedelta(**kwargs)
        return self.current


@dataclass(frozen=True)
class ArrivalQuery:
    wedding_id: str
    arrival_id: str
    mode: Mode
    service_number: str
    service_date: str  # YYYY-MM-DD (origin service date for trains, scheduled date for flights)
    destination: str  # Station or airport code
    operating_carrier: str | None = None  # Used for flight codeshare deduplication
    stop_sequence: int | None = None  # Disambiguates repeated station names


@dataclass(frozen=True)
class ArrivalObservation:
    arrival_id: str
    mode: Mode
    source: str  # e.g. "MOCK_TRAIN_API", "LIVE_TRAIN_API", "SIMULATOR"
    service_number: str
    service_date: str
    destination: str
    scheduled_at: datetime | None
    estimated_at: datetime | None
    actual_at: datetime | None
    status: ArrivalStatus
    observed_at: datetime | None
    received_at: datetime
    sequence: int | None = None
    terminal_or_platform: str | None = None
    operating_service: str | None = None
    codeshare_aliases: tuple[str, ...] = ()
    baggage_ready: bool = False  # Landing alone never sets readiness
    is_mock: bool = False
    raw_provenance: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TypedFault:
    kind: FaultKind
    provider: str
    message: str
    status_code: int | None = None
    retryable: bool = False
    retry_after_seconds: int | None = None
    rate_limit_headers: dict[str, str] = field(default_factory=dict)
    is_mock: bool = False


@dataclass(frozen=True)
class FetchResult:
    ok: bool
    observation: ArrivalObservation | None = None
    fault: TypedFault | None = None
    deduplicated: bool = False
    skipped_completed: bool = False
    rate_limit_headers: dict[str, str] = field(default_factory=dict)
    top_level_keys: tuple[str, ...] = ()
    schema_shape: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ManualOverride:
    arrival_id: str
    estimated_at: datetime | None
    status: ArrivalStatus | None
    reason: str
    expires_at: datetime
    cleared: bool = False


@dataclass(frozen=True)
class FreshnessPolicy:
    u_base_min: float = 5.0
    alpha_age: float = 0.25
    beta_fog: float = 15.0
    fog_severity: float = 0.0  # 0.0 to 1.0
    stale_after_min: int = 30
    slack_min: int = 10
    exit_buffer_min: int = 10
    marginal_confirmations_required: int = 2
    marginal_band_min: int = 5
    max_wait_threshold_min: int = 30


@dataclass(frozen=True)
class UncertaintyWindow:
    eta: datetime | None
    earliest: datetime | None
    latest: datetime | None
    uncertainty_min: float | None
    age_min: float | None
    reliability: str  # HIGH | MEDIUM | LOW | STALE | UNKNOWN
    is_heuristic: bool = True


@dataclass(frozen=True)
class ReadinessEstimate:
    arrival_id: str
    predicted_readiness: datetime | None
    confirmed_readiness: datetime | None
    state: ReadinessState
    window: UncertaintyWindow


@dataclass(frozen=True)
class NormalizedEvent:
    schema_version: int
    event_id: str
    wedding_id: str
    event_type: str  # ARRIVAL_UPDATED | ARRIVAL_EXCEPTION | FEED_CONFLICT
    source: str
    observed_at: datetime | None
    received_at: datetime
    is_mock: bool
    payload: dict[str, Any]


@dataclass(frozen=True)
class NormalizationResult:
    accepted: bool
    action: str  # TRIGGER_REPAIR | UPDATE_ESTIMATE_ONLY | PENDING_CONFIRMATION | IGNORED | CONFLICT
    ignored_reason: str | None = None
    event: NormalizedEvent | None = None
    readiness: ReadinessEstimate | None = None
    consecutive_marginal_count: int = 0


@dataclass(frozen=True)
class Group:
    group_id: str
    family_name: str
    arrival_id: str
    origin_meeting_point: str
    destination: str
    people: int
    bags: int
    assistance_needs: bool
    priority: bool
    max_wait_min: int
    predicted_readiness: datetime | None
    confirmed_readiness: datetime | None = None
    readiness_state: ReadinessState = ReadinessState.WAITING_INDOORS
    assigned_run_id: str | None = None


@dataclass(frozen=True)
class Cab:
    cab_id: str
    driver_id: str
    vehicle_label: str
    registration: str
    usable_seats: int
    bag_capacity: int
    wheelchair_accessible: bool = False


@dataclass(frozen=True)
class Run:
    run_id: str
    cab_id: str
    driver_id: str
    origin: str
    destination: str
    departure: datetime
    expected_finish: datetime
    turnaround_min: int
    group_ids: tuple[str, ...]
    commitment: CommitmentLevel
    state: RunState
    version: int
    meeting_point_confirmed: str | None = None
    boarded_group_ids: tuple[str, ...] = ()
    resolved_no_show_group_ids: tuple[str, ...] = ()
    issue_reported: str | None = None
    issue_kind: IssueKind | None = None
    issue_status: str | None = None  # PENDING_COORDINATOR_ACK | ACKNOWLEDGED | HANDED_OFF
    issue_reported_at: datetime | None = None
    coordinator_ack_required: bool = False
    handoff_note: str | None = None
    onboard_groups_at_issue: tuple[str, ...] = ()
    handed_off_group_ids: tuple[str, ...] = ()
    handoff_target_run_id: str | None = None
    handoff_target_cab_id: str | None = None


@dataclass(frozen=True)
class WeddingSnapshot:
    wedding_id: str
    timezone: str
    revision: int
    groups: dict[str, Group]
    cabs: dict[str, Cab]
    runs: dict[str, Run]
    coordinator_contact: str = ""
    last_sync_at: datetime | None = None
    is_mock: bool = False


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    role: str  # DRIVER | GUEST | COORDINATOR
    wedding_id: str
    group_id: str | None = None


@dataclass(frozen=True)
class DriverCommand:
    run_id: str
    action: str  # CONFIRM | START_JOURNEY | ARRIVE | BOARD_GROUP | MARK_NO_SHOW | PICK_UP | COMPLETE | REPORT_ISSUE
    expected_revision: int
    run_version: int
    idempotency_key: str
    group_id: str | None = None
    meeting_point: str | None = None
    issue_reason: str | None = None
    issue_kind: IssueKind | str | None = None
    handoff_note: str | None = None
    reported_at: datetime | None = None
    target_run_id: str | None = None
    target_cab_id: str | None = None
    removed_group_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class TransitionPatch:
    accepted: bool
    new_revision: int
    run: Run
    changed_group_states: dict[str, ReadinessState]
    requires_coordinator_ack: bool = False
    documented_handoff: dict[str, Any] | None = None
    idempotent_replay: bool = False


@dataclass(frozen=True)
class TransitionRejection:
    accepted: bool = False
    status_code: int = 422
    code: str = "INVALID_TRANSITION"
    message: str = ""
    retryable: bool = False
    current_revision: int | None = None
    unresolved_group_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class DriverProjection:
    wedding_id: str
    revision: int
    run_id: str | None
    run_version: int | None
    state: RunState | None
    meeting_point: str | None
    departure: datetime | None
    total_people: int
    total_bags: int
    groups: tuple[dict[str, Any], ...]
    next_legal_action: str | None
    last_sync_at: datetime | None
    coordinator_ack_required: bool = False
    issue_kind: str | None = None
    issue_status: str | None = None
    issue_reported: str | None = None
    handoff_note: str | None = None
    handoff_target_run_id: str | None = None
    handoff_target_cab_id: str | None = None
    issue_reported_at: datetime | None = None
    is_mock: bool = False


@dataclass(frozen=True)
class GuestProjection:
    wedding_id: str
    revision: int
    group_id: str
    family_name: str
    readiness_state: ReadinessState
    approach_instruction: bool
    meeting_point: str | None
    vehicle_label: str | None
    registration: str | None
    driver_name: str | None
    eta_minutes: int | None
    stale_feed: bool
    coordinator_contact: str
    last_sync_at: datetime | None
    message_key: str
    is_mock: bool = False


@dataclass(frozen=True)
class RecipientMessage:
    logical_message_id: str
    recipient_id: str
    role: str
    revision: int
    change_kind: str
    message_key: str
    payload: dict[str, Any]
    suppressed: bool = False
