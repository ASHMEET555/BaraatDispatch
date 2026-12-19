/**
 * PROVISIONAL TYPES — Aligned with Ashmeet A1 (`contracts/v1/wedding-101.json`)
 * and `plan.md` Section 4/6. Update if `contracts/v1/` adds OpenAPI/JSON schemas.
 */

export type Locale = "en" | "hi";

export type PeopleRole = "DRIVER" | "GUEST";

export type RunState =
  | "AVAILABLE"
  | "ASSIGNED"
  | "CONFIRMED"
  | "EN_ROUTE"
  | "ARRIVED"
  | "PICKED_UP"
  | "COMPLETED"
  | "UNAVAILABLE";

export type ReadinessState =
  | "EXPECTED_ARRIVAL"
  | "ARRIVED_AT_STATION"
  | "WAITING_INDOORS"
  | "READY_FOR_PICKUP"
  | "VEHICLE_AT_MEETING_POINT"
  | "PICKED_UP";

export type DriverAction =
  | "CONFIRM"
  | "START_JOURNEY"
  | "ARRIVE"
  | "BOARD_GROUP"
  | "MARK_NO_SHOW"
  | "PICK_UP"
  | "COMPLETE"
  | "REPORT_ISSUE";

export type IssueKind =
  | "BREAKDOWN"
  | "TRAFFIC_BLOCK"
  | "WRONG_GATE"
  | "GUEST_DELAY"
  | "ASSISTANCE_NEEDED"
  | "OTHER";

export type IssueStatus = "PENDING_COORDINATOR_ACK" | "ACKNOWLEDGED" | "HANDED_OFF";

export type MockScenario =
  | "normal"
  | "driver_arrived"
  | "offline"
  | "offline_then_reconcile"
  | "stale_409"
  | "expired_401"
  | "forbidden_403"
  | "manual_override"
  | "race_driver_first"
  | "race_planner_first"
  | "driver_issue_handoff"
  | "pooled_partial_no_show"
  | "guest_wrong_scope_403"
  | "session_expired_401"
  | "reassigned_suppress_old_inbox"
  | "fault_auth_401"
  | "fault_rate_limit_429"
  | "fault_5xx_circuit_open"
  | "fault_diversion_and_terminal_change";

export type SourceHealthState =
  | "HEALTHY"
  | "DEGRADED"
  | "RATE_LIMITED"
  | "AUTH_ERROR"
  | "CIRCUIT_OPEN"
  | "OFFLINE"
  | "MOCK_ONLY";

export interface ScopedSession {
  token: string;
  weddingId: string;
  role: PeopleRole;
  actorId: string;
  groupId?: string;
  expiresAt: string;
  isMock: boolean;
}

export interface RunActionRequest {
  action: DriverAction;
  runVersion: number;
  expectedRevision: number;
  idempotencyKey: string;
  groupId?: string;
  meetingPoint?: string;
  issueKind?: IssueKind;
  issueReason?: string;
  handoffNote?: string;
}

export interface ReadinessRequest {
  status: "READY" | "NEEDS_ASSISTANCE";
  expectedRevision: number;
  idempotencyKey: string;
}

export interface InboxEntry {
  logicalMessageId: string;
  revision: number;
  changeKind: string;
  messageKey: string;
  createdAt: string;
  suppressed?: boolean;
  meetingPoint?: string | null;
  vehicleLabel?: string | null;
  registration?: string | null;
  approachInstruction?: boolean;
}

export interface InboxResponse {
  items: InboxEntry[];
  nextCursor: string | null;
  isMock: boolean;
}

export interface DriverGroupSummary {
  groupId: string;
  familyName: string;
  people: number;
  bags: number;
  assistanceNeeds: boolean;
  meetingPoint: string;
  boarded: boolean;
  noShow: boolean;
}

export interface DriverView {
  weddingId: string;
  revision: number;
  runId: string | null;
  runVersion: number | null;
  cabLabel?: string | null;
  origin?: string | null;
  destination?: string | null;
  state: RunState | null;
  rosterLocked: boolean;
  meetingPoint: string | null;
  departure: string | null;
  totalPeople: number;
  totalBags: number;
  groups: DriverGroupSummary[];
  nextLegalAction: DriverAction | null;
  lastSyncAt: string | null;
  coordinatorAckRequired?: boolean;
  issueKind?: IssueKind | null;
  issueStatus?: IssueStatus | null;
  issueReported?: string | null;
  handoffNote?: string | null;
  handoffTargetRunId?: string | null;
  handoffTargetCabId?: string | null;
  issueReportedAt?: string | null;
  staleFeed?: boolean;
  isMock: boolean;
}

export interface GuestView {
  weddingId: string;
  revision: number;
  groupId: string;
  familyName: string;
  readinessState: ReadinessState;
  assistanceRequested: boolean;
  approachInstruction: boolean;
  meetingPoint: string | null;
  vehicleLabel: string | null;
  registration: string | null;
  driverName: string | null;
  etaMinutes: number | null;
  staleFeed: boolean;
  coordinatorContact: string;
  lastSyncAt: string | null;
  messageKey: string;
  outdoorApproachTimestamp?: string | null;
  actualOutdoorWaitMin?: number | null;
  readinessToPickupWaitMin?: number | null;
  inbox: InboxEntry[];
  isMock: boolean;
}

export interface ManualOverrideInfo {
  reason: string;
  expiresAt: string;
  estimatedAt: string | null;
}

export interface ArrivalHealthItem {
  arrivalId: string;
  mode: "TRAIN" | "FLIGHT";
  source: string;
  providerName: string;
  state: SourceHealthState;
  serviceNumber: string;
  status: string;
  reliability: "HIGH" | "MEDIUM" | "LOW" | "STALE" | "UNKNOWN";
  ageMinutes: number | null;
  etaIso: string | null;
  earliestIso: string | null;
  latestIso: string | null;
  isHeuristic: boolean;
  retryAfterSec?: number | null;
  quotaRemaining?: number | null;
  feedConflict?: boolean;
  manualRecoveryRecommended?: boolean;
  manualOverride?: ManualOverrideInfo | null;
  healthy: boolean;
  errorMessage?: string | null;
  isMock: boolean;
}

export interface PeopleErrorShape {
  statusCode: number;
  code: string;
  message: string;
  retryable: boolean;
  retryAfterSec?: number;
  currentRevision?: number;
  traceId?: string;
}
