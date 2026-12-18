/**
 * PROVISIONAL TYPES — Pending canonical `contracts/v1/` schemas from Ashmeet (A1).
 * Do not treat these as final wire contracts; align once `contracts/v1/` is published.
 */

export type Locale = "en" | "hi";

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
  state: RunState | null;
  meetingPoint: string | null;
  departure: string | null;
  totalPeople: number;
  totalBags: number;
  groups: DriverGroupSummary[];
  nextLegalAction: DriverAction | null;
  lastSyncAt: string | null;
  coordinatorAckRequired?: boolean;
  isMock: boolean;
}

export interface GuestView {
  weddingId: string;
  revision: number;
  groupId: string;
  familyName: string;
  readinessState: ReadinessState;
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
  isMock: boolean;
}

export interface ArrivalHealthItem {
  arrivalId: string;
  mode: "TRAIN" | "FLIGHT";
  serviceNumber: string;
  reliability: "HIGH" | "MEDIUM" | "LOW" | "STALE" | "UNKNOWN";
  ageMinutes: number | null;
  earliestIso: string | null;
  latestIso: string | null;
  isHeuristic: boolean;
  isMock: boolean;
}
