import { PeopleApiError, type PeopleTransport, type RequestOptions } from "./client";
import type {
  ArrivalHealthItem,
  DriverAction,
  DriverGroupSummary,
  DriverView,
  GuestView,
  InboxEntry,
  InboxResponse,
  IssueKind,
  IssueStatus,
  MockScenario,
  ReadinessRequest,
  ReadinessState,
  RunActionRequest,
  RunState,
  ScopedSession,
} from "./types";

interface MockGroupRecord {
  groupId: string;
  familyName: string;
  arrivalId: string;
  people: number;
  bags: number;
  priority: boolean;
  maxWaitMin: number;
  readyAt: string;
  meetingPoint: string;
  assignedRunId: string;
  readinessState: ReadinessState;
  assistanceNeeds: boolean;
}

interface MockRunRecord {
  runId: string;
  cabId: string;
  vehicleLabel: string;
  registration: string;
  driverId: string;
  driverName: string;
  origin: string;
  destination: string;
  departure: string;
  state: RunState;
  version: number;
  rosterLocked: boolean;
  meetingPointConfirmed: string | null;
  boardedGroupIds: string[];
  noShowGroupIds: string[];
  issueReported: string | null;
  issueKind: IssueKind | null;
  issueStatus: IssueStatus | null;
  issueReportedAt: string | null;
  handoffNote: string | null;
  handoffTargetRunId: string | null;
  handoffTargetCabId: string | null;
  coordinatorAckRequired: boolean;
  groupIds: string[];
}

interface MockState {
  weddingId: string;
  revision: number;
  scenario: MockScenario;
  delayAppliedMin?: number;
  offlinePendingReconcile: boolean;
  lastSyncAt: string;
  coordinatorContact: string;
  groups: Record<string, MockGroupRecord>;
  runs: Record<string, MockRunRecord>;
  inboxByGroup: Record<string, InboxEntry[]>;
  seenIdempotency: Record<string, DriverView | GuestView>;
}

const STORAGE_KEY = "baraat_dispatch_mock_state_v1";
const CHANNEL_NAME = "baraat_dispatch_mock_sync";

function buildInitialG1State(): MockState {
  return {
    weddingId: "101",
    revision: 1,
    scenario: "normal",
    offlinePendingReconcile: false,
    lastSyncAt: "2026-12-19T04:45:00+05:30",
    coordinatorContact: "+91-98000-00101",
    groups: {
      G1: {
        groupId: "G1",
        familyName: "Sharma",
        arrivalId: "T2",
        people: 2,
        bags: 1,
        priority: true,
        maxWaitMin: 20,
        readyAt: "2026-12-19T05:05:00+05:30",
        meetingPoint: "Gate 2",
        assignedRunId: "R1",
        readinessState: "WAITING_INDOORS",
        assistanceNeeds: false,
      },
      G2: {
        groupId: "G2",
        familyName: "Mehta",
        arrivalId: "T1",
        people: 2,
        bags: 2,
        priority: false,
        maxWaitMin: 30,
        readyAt: "2026-12-19T05:10:00+05:30",
        meetingPoint: "Gate 2",
        assignedRunId: "R1",
        readinessState: "EXPECTED_ARRIVAL",
        assistanceNeeds: false,
      },
      G3: {
        groupId: "G3",
        familyName: "Kapoor",
        arrivalId: "F1",
        people: 4,
        bags: 3,
        priority: false,
        maxWaitMin: 30,
        readyAt: "2026-12-19T06:00:00+05:30",
        meetingPoint: "T3 Pillar 4",
        assignedRunId: "R2",
        readinessState: "EXPECTED_ARRIVAL",
        assistanceNeeds: false,
      },
      G4: {
        groupId: "G4",
        familyName: "Gill",
        arrivalId: "F2",
        people: 2,
        bags: 2,
        priority: false,
        maxWaitMin: 30,
        readyAt: "2026-12-19T06:10:00+05:30",
        meetingPoint: "T3 Pillar 4",
        assignedRunId: "R3",
        readinessState: "EXPECTED_ARRIVAL",
        assistanceNeeds: false,
      },
    },
    runs: {
      R1: {
        runId: "R1",
        cabId: "Cab 01",
        vehicleLabel: "White Innova",
        registration: "DL-01-BD-0101",
        driverId: "D1",
        driverName: "Rajesh",
        origin: "NDLS · Gate 2",
        destination: "Hotel",
        departure: "2026-12-19T05:15:00+05:30",
        state: "CONFIRMED",
        version: 1,
        rosterLocked: false,
        meetingPointConfirmed: null,
        boardedGroupIds: [],
        noShowGroupIds: [],
        issueReported: null,
        issueKind: null,
        issueStatus: null,
        issueReportedAt: null,
        handoffNote: null,
        handoffTargetRunId: null,
        handoffTargetCabId: null,
        coordinatorAckRequired: false,
        groupIds: ["G1", "G2"],
      },
      R2: {
        runId: "R2",
        cabId: "Cab 02",
        vehicleLabel: "Innova Crysta",
        registration: "DL-01-BD-0202",
        driverId: "D2",
        driverName: "Vikram",
        origin: "DEL · T3 Pillar 4",
        destination: "Hotel",
        departure: "2026-12-19T06:05:00+05:30",
        state: "ASSIGNED",
        version: 1,
        rosterLocked: false,
        meetingPointConfirmed: null,
        boardedGroupIds: [],
        noShowGroupIds: [],
        issueReported: null,
        issueKind: null,
        issueStatus: null,
        issueReportedAt: null,
        handoffNote: null,
        handoffTargetRunId: null,
        handoffTargetCabId: null,
        coordinatorAckRequired: false,
        groupIds: ["G3"],
      },
      R3: {
        runId: "R3",
        cabId: "Cab 03",
        vehicleLabel: "Dzire Sedan",
        registration: "DL-01-BD-0303",
        driverId: "D3",
        driverName: "Suresh",
        origin: "DEL · T3 Pillar 4",
        destination: "Hotel",
        departure: "2026-12-19T06:15:00+05:30",
        state: "ASSIGNED",
        version: 1,
        rosterLocked: false,
        meetingPointConfirmed: null,
        boardedGroupIds: [],
        noShowGroupIds: [],
        issueReported: null,
        issueKind: null,
        issueStatus: null,
        issueReportedAt: null,
        handoffNote: null,
        handoffTargetRunId: null,
        handoffTargetCabId: null,
        coordinatorAckRequired: false,
        groupIds: ["G4"],
      },
    },
    inboxByGroup: {
      G1: [
        {
          logicalMessageId: "101:rev1:G1:ASSIGNED",
          revision: 1,
          changeKind: "ASSIGNED",
          messageKey: "guest.status.wait_indoors",
          createdAt: "2026-12-19T04:45:00+05:30",
          approachInstruction: false,
        },
      ],
      G2: [
        {
          logicalMessageId: "101:rev0:G2:OLD_GATE",
          revision: 0,
          changeKind: "REASSIGNED",
          messageKey: "guest.status.approach_meeting_point",
          createdAt: "2026-12-19T04:30:00+05:30",
          suppressed: true,
          meetingPoint: "Gate 1",
          approachInstruction: false,
        },
        {
          logicalMessageId: "101:rev1:G2:ASSIGNED",
          revision: 1,
          changeKind: "ASSIGNED",
          messageKey: "guest.status.wait_indoors",
          createdAt: "2026-12-19T04:45:00+05:30",
          approachInstruction: false,
        },
      ],
      G3: [],
      G4: [],
    },
    seenIdempotency: {},
  };
}

function nextLegalActionForRun(run: MockRunRecord): DriverAction | null {
  switch (run.state) {
    case "ASSIGNED":
      return "CONFIRM";
    case "CONFIRMED":
      return "START_JOURNEY";
    case "EN_ROUTE":
      return "ARRIVE";
    case "ARRIVED": {
      const unresolved = run.groupIds.filter(
        (id) => !run.boardedGroupIds.includes(id) && !run.noShowGroupIds.includes(id)
      );
      if (run.groupIds.length > 1 && unresolved.length > 0) {
        return "BOARD_GROUP";
      }
      return "PICK_UP";
    }
    case "PICKED_UP":
      return "COMPLETE";
    default:
      return null;
  }
}

export class MockPeopleApi implements PeopleTransport {
  private state: MockState = buildInitialG1State();
  private channel: BroadcastChannel | null = null;
  private bridgeAttached = false;

  private ensureBrowserBridge(): void {
    if (this.bridgeAttached || typeof window === "undefined") return;
    this.bridgeAttached = true;
    try {
      if ("BroadcastChannel" in window) {
        this.channel = new BroadcastChannel(CHANNEL_NAME);
        this.channel.onmessage = () => {
          this.syncFromStorage();
        };
      }
      window.addEventListener("storage", (evt) => {
        if (evt.key === STORAGE_KEY) {
          this.syncFromStorage();
        }
      });
    } catch {
      // Ignore restricted storage contexts
    }
    (window as unknown as Record<string, unknown>).__baraatMock = this;
  }

  private syncFromStorage(): void {
    if (typeof window === "undefined") return;
    this.ensureBrowserBridge();
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw) as MockState;
      if (parsed && parsed.weddingId && parsed.runs && parsed.groups) {
        this.state = parsed;
      }
    } catch {
      // Ignore invalid local storage state
    }
  }

  private persistToStorage(): void {
    if (typeof window === "undefined") return;
    this.ensureBrowserBridge();
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(this.state));
      this.channel?.postMessage({ revision: this.state.revision });
    } catch {
      // Ignore storage quota or private browsing errors
    }
  }

  getScenario(): MockScenario {
    this.syncFromStorage();
    return this.state.scenario;
  }

  resetMockState(): void {
    this.state = buildInitialG1State();
    this.persistToStorage();
  }

  setScenario(scenario: MockScenario): void {
    if (
      scenario === "normal" ||
      scenario === "manual_override" ||
      scenario === "race_driver_first" ||
      scenario === "fault_auth_401" ||
      scenario === "fault_rate_limit_429" ||
      scenario === "fault_5xx_circuit_open" ||
      scenario === "fault_diversion_and_terminal_change"
    ) {
      this.resetMockState();
      this.state.scenario = scenario;
      this.persistToStorage();
      return;
    }

    if (scenario === "offline_then_reconcile") {
      this.resetMockState();
      this.state.scenario = scenario;
      this.state.offlinePendingReconcile = true;
      this.persistToStorage();
      return;
    }

    if (scenario === "pooled_partial_no_show") {
      this.resetMockState();
      this.state.scenario = scenario;
      const r1 = this.state.runs.R1;
      r1.state = "ARRIVED";
      r1.rosterLocked = true;
      r1.meetingPointConfirmed = "Gate 2";
      r1.version += 1;
      this.state.revision += 1;
      this.state.groups.G1.readinessState = "VEHICLE_AT_MEETING_POINT";
      this.state.groups.G2.readinessState = "VEHICLE_AT_MEETING_POINT";
      this.persistToStorage();
      return;
    }

    if (scenario === "driver_issue_handoff") {
      this.resetMockState();
      this.state.scenario = scenario;
      const r1 = this.state.runs.R1;
      r1.state = "PICKED_UP";
      r1.rosterLocked = true;
      r1.meetingPointConfirmed = "Gate 2";
      r1.boardedGroupIds = ["G1", "G2"];
      r1.version = 3;
      this.state.revision = 4;
      this.state.groups.G1.readinessState = "PICKED_UP";
      this.state.groups.G2.readinessState = "PICKED_UP";
      this.persistToStorage();
      return;
    }

    if (scenario === "race_planner_first") {
      this.resetMockState();
      this.state.scenario = scenario;
      // Bump authoritative server state while an already-open Driver tab holds rev 1 / ver 1
      this.state.revision = 2;
      this.state.runs.R1.version = 2;
      this.state.runs.R1.origin = "NDLS · Gate 4 (Reassigned)";
      this.state.groups.G1.meetingPoint = "Gate 4";
      this.state.groups.G2.meetingPoint = "Gate 4";
      this.persistToStorage();
      return;
    }

    if (scenario === "reassigned_suppress_old_inbox") {
      this.resetMockState();
      this.state.scenario = scenario;
      this.state.revision = 4;
      this.state.runs.R1.origin = "NDLS · Gate 4";
      this.state.groups.G1.meetingPoint = "Gate 4";
      this.state.groups.G1.readinessState = "WAITING_INDOORS";
      this.state.inboxByGroup.G1 = [
        {
          logicalMessageId: "101:rev4:G1:REASSIGNED",
          revision: 4,
          changeKind: "REASSIGNED",
          messageKey: "guest.status.reassigned",
          createdAt: "2026-12-19T05:08:00+05:30",
          approachInstruction: false,
        },
        {
          logicalMessageId: "101:rev3:G1:WAIT_INDOORS",
          revision: 3,
          changeKind: "GATE_UPDATED",
          messageKey: "guest.status.wait_indoors",
          createdAt: "2026-12-19T05:07:00+05:30",
          approachInstruction: false,
        },
        {
          logicalMessageId: "101:rev2:G1:OLD_ARRIVED",
          revision: 2,
          changeKind: "DRIVER_ARRIVED",
          messageKey: "guest.status.approach_meeting_point",
          createdAt: "2026-12-19T05:06:00+05:30",
          suppressed: true,
          meetingPoint: null,
          approachInstruction: false,
        },
        {
          logicalMessageId: "101:rev1:G1:ASSIGNED",
          revision: 1,
          changeKind: "ASSIGNED",
          messageKey: "guest.status.wait_indoors",
          createdAt: "2026-12-19T04:45:00+05:30",
          approachInstruction: false,
        },
      ];
      this.persistToStorage();
      return;
    }

    if (scenario === "driver_arrived") {
      this.resetMockState();
      this.state.scenario = scenario;
      const r1 = this.state.runs.R1;
      r1.state = "ARRIVED";
      r1.rosterLocked = true;
      r1.meetingPointConfirmed = "Gate 2";
      r1.version += 1;
      this.state.revision += 1;
      for (const gid of r1.groupIds) {
        const g = this.state.groups[gid];
        if (g.meetingPoint === "Gate 2") {
          g.readinessState = "VEHICLE_AT_MEETING_POINT";
          this.state.inboxByGroup[gid].unshift({
            logicalMessageId: `101:rev${this.state.revision}:${gid}:ARRIVED`,
            revision: this.state.revision,
            changeKind: "DRIVER_ARRIVED",
            messageKey: "guest.status.approach_meeting_point",
            createdAt: "2026-12-19T05:06:00+05:30",
            meetingPoint: "Gate 2",
            vehicleLabel: r1.vehicleLabel,
            registration: r1.registration,
            approachInstruction: true,
          });
        }
      }
      this.persistToStorage();
      return;
    }

    this.state.scenario = scenario;
    this.state.offlinePendingReconcile = false;
    this.persistToStorage();
  }

  /**
   * Mock-only coordinator/planner simulation helper for multi-tab race & handoff testing.
   */
  simulatePlannerReassign(runId: string, newMeetingPoint: string): { ok: boolean; code?: string; revision: number } {
    this.syncFromStorage();
    const run = this.state.runs[runId];
    if (!run) return { ok: false, code: "RUN_NOT_FOUND", revision: this.state.revision };
    if (run.rosterLocked || run.state === "EN_ROUTE" || run.state === "ARRIVED" || run.state === "PICKED_UP") {
      return { ok: false, code: "ONBOARD_PASSENGERS_PROTECTED", revision: this.state.revision };
    }
    this.state.revision += 1;
    run.version += 1;
    run.origin = `NDLS · ${newMeetingPoint}`;
    for (const gid of run.groupIds) {
      this.state.groups[gid].meetingPoint = newMeetingPoint;
      this.state.inboxByGroup[gid].unshift({
        logicalMessageId: `101:rev${this.state.revision}:${gid}:GATE_UPDATED`,
        revision: this.state.revision,
        changeKind: "GATE_UPDATED",
        messageKey: "guest.status.wait_indoors",
        createdAt: new Date().toISOString(),
        meetingPoint: newMeetingPoint,
        approachInstruction: false,
      });
    }
    this.state.lastSyncAt = new Date().toISOString();
    this.persistToStorage();
    return { ok: true, revision: this.state.revision };
  }

  simulateCoordinatorAckAndHandoff(
    runId = "R1",
    targetRunId = "R2",
    targetCabId = "Cab 02",
    note = "Relief cab dispatched; passengers handed off safely"
  ): DriverView {
    this.syncFromStorage();
    const run = this.state.runs[runId];
    if (!run) {
      throw new PeopleApiError({
        statusCode: 404,
        code: "RUN_NOT_FOUND",
        message: "Run not found.",
        retryable: false,
      });
    }
    run.issueStatus = "HANDED_OFF";
    run.coordinatorAckRequired = false;
    run.handoffTargetRunId = targetRunId;
    run.handoffTargetCabId = targetCabId;
    run.handoffNote = note;
    run.version += 1;
    this.state.revision += 1;
    this.state.lastSyncAt = new Date().toISOString();
    this.persistToStorage();
    return this.projectDriver(run.driverId);
  }

  getCoordinatorSnapshot() {
    this.syncFromStorage();
    return {
      weddingId: this.state.weddingId,
      revision: this.state.revision,
      scenario: this.state.scenario,
      delayAppliedMin: this.state.delayAppliedMin ?? 0,
      lastSyncAt: this.state.lastSyncAt,
      runs: Object.values(this.state.runs).map((r) => ({ ...r })),
      groups: Object.values(this.state.groups).map((g) => ({ ...g })),
    };
  }

  simulateDelayProposal(delayMinutes = 45): { revision: number; delayAppliedMin: number } {
    this.syncFromStorage();
    this.state.delayAppliedMin = delayMinutes;
    this.state.revision += 1;
    const r1 = this.state.runs.R1;
    const r2 = this.state.runs.R2;
    if (r1 && !r1.rosterLocked && r1.state !== "EN_ROUTE" && r1.state !== "ARRIVED" && r1.state !== "PICKED_UP") {
      r1.version += 1;
      r1.origin = `NDLS · Gate 4 (Fog +${delayMinutes}m)`;
      this.state.groups.G1.meetingPoint = "Gate 4";
      // Repaired pooled plan shifts non-priority Mehta (G2) to relief Cab 02 (R2) if still unassigned/assigned
      if (r1.groupIds.includes("G2") && r2) {
        r1.groupIds = r1.groupIds.filter((id) => id !== "G2");
        if (!r2.groupIds.includes("G2")) {
          r2.groupIds.push("G2");
        }
        r2.version += 1;
        this.state.groups.G2.assignedRunId = "R2";
        this.state.groups.G2.meetingPoint = "Gate 4";
      }
    }
    for (const gid of ["G1", "G2"]) {
      this.state.inboxByGroup[gid].unshift({
        logicalMessageId: `101:rev${this.state.revision}:${gid}:FOG_DELAY`,
        revision: this.state.revision,
        changeKind: "GATE_UPDATED",
        messageKey: "guest.status.wait_indoors",
        createdAt: new Date().toISOString(),
        meetingPoint: this.state.groups[gid]?.meetingPoint ?? "Gate 4",
        approachInstruction: false,
      });
    }
    this.state.lastSyncAt = new Date().toISOString();
    this.persistToStorage();
    return { revision: this.state.revision, delayAppliedMin: delayMinutes };
  }

  reconcileAfterOffline(): void {
    this.syncFromStorage();
    if (!this.state.offlinePendingReconcile) return;
    this.state.offlinePendingReconcile = false;
    this.state.scenario = "normal";
    this.state.revision += 1;
    const r1 = this.state.runs.R1;
    r1.version += 1;
    r1.origin = "NDLS · Gate 4 (Reassigned)";
    this.state.groups.G1.meetingPoint = "Gate 4";
    this.state.groups.G2.meetingPoint = "Gate 4";
    this.state.inboxByGroup.G1.unshift({
      logicalMessageId: `101:rev${this.state.revision}:G1:RECONCILED`,
      revision: this.state.revision,
      changeKind: "GATE_UPDATED",
      messageKey: "guest.status.wait_indoors",
      createdAt: new Date().toISOString(),
      meetingPoint: "Gate 4",
      approachInstruction: false,
    });
    this.state.lastSyncAt = new Date().toISOString();
    this.persistToStorage();
  }

  private checkSignal(options?: RequestOptions): void {
    if (options?.signal?.aborted) {
      throw new DOMException("The operation was aborted.", "AbortError");
    }
  }

  private assertScenarioAllowsRead(session: ScopedSession): void {
    if (this.state.scenario === "expired_401" || this.state.scenario === "session_expired_401") {
      throw new PeopleApiError({
        statusCode: 401,
        code: "SESSION_EXPIRED",
        message: "Invitation session has expired.",
        retryable: false,
      });
    }
    if (this.state.scenario === "forbidden_403" || this.state.scenario === "guest_wrong_scope_403") {
      throw new PeopleApiError({
        statusCode: 403,
        code: "FORBIDDEN_SCOPE",
        message: "Resource is outside your family or driver scope.",
        retryable: false,
      });
    }
    if (session.weddingId !== this.state.weddingId) {
      throw new PeopleApiError({
        statusCode: 404,
        code: "NOT_FOUND",
        message: "Wedding not accessible.",
        retryable: false,
      });
    }
  }

  private projectDriver(driverId: string): DriverView {
    const run =
      Object.values(this.state.runs).find(
        (r) => r.driverId === driverId && r.state !== "COMPLETED"
      ) ?? Object.values(this.state.runs).find((r) => r.driverId === driverId);

    if (!run) {
      return {
        weddingId: this.state.weddingId,
        revision: this.state.revision,
        runId: null,
        runVersion: null,
        state: null,
        rosterLocked: false,
        meetingPoint: null,
        departure: null,
        totalPeople: 0,
        totalBags: 0,
        groups: [],
        nextLegalAction: null,
        lastSyncAt: this.state.lastSyncAt,
        staleFeed: this.state.scenario === "offline",
        isMock: true,
      };
    }

    const groups: DriverGroupSummary[] = run.groupIds.map((gid) => {
      const g = this.state.groups[gid];
      return {
        groupId: g.groupId,
        familyName: g.familyName,
        people: g.people,
        bags: g.bags,
        assistanceNeeds: g.assistanceNeeds,
        meetingPoint: g.meetingPoint,
        boarded: run.boardedGroupIds.includes(gid),
        noShow: run.noShowGroupIds.includes(gid),
      };
    });

    return {
      weddingId: this.state.weddingId,
      revision: this.state.revision,
      runId: run.runId,
      runVersion: run.version,
      cabLabel: `${run.cabId} · ${run.vehicleLabel} (${run.registration})`,
      origin: run.origin,
      destination: run.destination,
      state: run.state,
      rosterLocked: run.rosterLocked,
      meetingPoint: run.meetingPointConfirmed ?? run.origin,
      departure: run.departure,
      totalPeople: groups.reduce((acc, g) => acc + g.people, 0),
      totalBags: groups.reduce((acc, g) => acc + g.bags, 0),
      groups,
      nextLegalAction: nextLegalActionForRun(run),
      lastSyncAt: this.state.lastSyncAt,
      coordinatorAckRequired: run.coordinatorAckRequired,
      issueKind: run.issueKind,
      issueStatus: run.issueStatus,
      issueReported: run.issueReported,
      handoffNote: run.handoffNote,
      handoffTargetRunId: run.handoffTargetRunId,
      handoffTargetCabId: run.handoffTargetCabId,
      issueReportedAt: run.issueReportedAt,
      staleFeed: this.state.scenario === "offline",
      isMock: true,
    };
  }

  private projectGuest(groupId: string): GuestView {
    const g = this.state.groups[groupId];
    if (!g) {
      throw new PeopleApiError({
        statusCode: 404,
        code: "GROUP_NOT_FOUND",
        message: "Guest group not accessible.",
        retryable: false,
      });
    }
    const run = this.state.runs[g.assignedRunId];
    const wrongGatePending = Boolean(
      run && run.issueKind === "WRONG_GATE" && run.issueStatus === "PENDING_COORDINATOR_ACK"
    );
    const driverArrivedHere =
      Boolean(run) &&
      !wrongGatePending &&
      run.state === "ARRIVED" &&
      run.meetingPointConfirmed === g.meetingPoint;

    let messageKey = "guest.status.wait_indoors";
    if (g.readinessState === "PICKED_UP") {
      messageKey = "guest.status.picked_up";
    } else if (driverArrivedHere) {
      messageKey = "guest.status.approach_meeting_point";
    } else if (!run) {
      messageKey = "guest.status.awaiting_assignment";
    }

    return {
      weddingId: this.state.weddingId,
      revision: this.state.revision,
      groupId: g.groupId,
      familyName: g.familyName,
      readinessState: driverArrivedHere ? "VEHICLE_AT_MEETING_POINT" : g.readinessState,
      assistanceRequested: g.assistanceNeeds,
      approachInstruction: driverArrivedHere,
      meetingPoint: driverArrivedHere ? g.meetingPoint : null,
      vehicleLabel: run ? run.vehicleLabel : null,
      registration: run ? run.registration : null,
      driverName: run ? run.driverName : null,
      etaMinutes: run ? 14 : null,
      staleFeed: this.state.scenario === "offline",
      coordinatorContact: this.state.coordinatorContact,
      lastSyncAt: this.state.lastSyncAt,
      messageKey,
      outdoorApproachTimestamp: driverArrivedHere ? "2026-12-19T05:06:00+05:30" : null,
      actualOutdoorWaitMin: driverArrivedHere ? 4 : null,
      readinessToPickupWaitMin: run ? 10 : null,
      inbox: [...(this.state.inboxByGroup[groupId] ?? [])],
      isMock: true,
    };
  }

  async exchangeSession(
    invitationToken: string,
    options?: RequestOptions
  ): Promise<ScopedSession> {
    this.checkSignal(options);
    this.syncFromStorage();
    if (
      invitationToken.includes("expired") ||
      this.state.scenario === "expired_401" ||
      this.state.scenario === "session_expired_401"
    ) {
      throw new PeopleApiError({
        statusCode: 401,
        code: "TOKEN_EXPIRED",
        message: "Invitation token expired.",
        retryable: false,
      });
    }
    if (
      invitationToken.includes("forbidden") ||
      this.state.scenario === "forbidden_403" ||
      this.state.scenario === "guest_wrong_scope_403"
    ) {
      throw new PeopleApiError({
        statusCode: 403,
        code: "FORBIDDEN_SCOPE",
        message: "Resource is outside your family or driver scope.",
        retryable: false,
      });
    }
    if (invitationToken.startsWith("drv-")) {
      const driverId = invitationToken.replace("drv-", "").toUpperCase();
      return {
        token: `mock-scoped-${driverId}`,
        weddingId: "101",
        role: "DRIVER",
        actorId: driverId,
        expiresAt: "2026-12-20T23:59:00+05:30",
        isMock: true,
      };
    }
    const groupId = invitationToken.startsWith("gst-")
      ? invitationToken.replace("gst-", "").toUpperCase()
      : "G1";
    return {
      token: `mock-scoped-${groupId}`,
      weddingId: "101",
      role: "GUEST",
      actorId: `USR-${groupId}`,
      groupId,
      expiresAt: "2026-12-20T23:59:00+05:30",
      isMock: true,
    };
  }

  async getPickup(
    session: ScopedSession,
    options?: RequestOptions
  ): Promise<DriverView | GuestView> {
    this.checkSignal(options);
    this.syncFromStorage();
    this.assertScenarioAllowsRead(session);
    if (this.state.scenario === "offline_then_reconcile" && this.state.offlinePendingReconcile) {
      throw new PeopleApiError({
        statusCode: 503,
        code: "OFFLINE",
        message: "Connection lost; retry to reconcile latest instructions.",
        retryable: true,
      });
    }
    if (session.role === "DRIVER") {
      return this.projectDriver(session.actorId);
    }
    return this.projectGuest(session.groupId ?? "G1");
  }

  async postRunAction(
    session: ScopedSession,
    runId: string,
    body: RunActionRequest,
    options?: RequestOptions
  ): Promise<DriverView> {
    this.checkSignal(options);
    this.syncFromStorage();
    this.assertScenarioAllowsRead(session);
    if (this.state.scenario === "offline") {
      throw new PeopleApiError({
        statusCode: 503,
        code: "OFFLINE",
        message: "Network unavailable; action not confirmed.",
        retryable: true,
      });
    }
    if (this.state.scenario === "stale_409") {
      this.state.revision += 1;
      this.state.runs[runId].version += 1;
      this.state.runs[runId].origin = "NDLS · Gate 4 (Reassigned)";
      this.state.groups.G1.meetingPoint = "Gate 4";
      this.state.groups.G2.meetingPoint = "Gate 4";
      this.state.scenario = "normal";
      this.persistToStorage();
      throw new PeopleApiError({
        statusCode: 409,
        code: "STALE_VERSION",
        message: "Schedule updated by coordinator. Refresh before repeating action.",
        retryable: false,
        currentRevision: this.state.revision,
      });
    }

    if (this.state.seenIdempotency[body.idempotencyKey]) {
      return this.state.seenIdempotency[body.idempotencyKey] as DriverView;
    }

    const run = this.state.runs[runId];
    if (!run || run.driverId !== session.actorId) {
      throw new PeopleApiError({
        statusCode: 403,
        code: "FORBIDDEN_DRIVER",
        message: "Run is not assigned to this driver.",
        retryable: false,
      });
    }
    if (body.expectedRevision !== this.state.revision || body.runVersion !== run.version) {
      throw new PeopleApiError({
        statusCode: 409,
        code: "STALE_VERSION",
        message: "Stale revision or run version. Refresh required.",
        retryable: false,
        currentRevision: this.state.revision,
      });
    }

    if (body.action === "CONFIRM" && run.state === "ASSIGNED") {
      run.state = "CONFIRMED";
    } else if (body.action === "START_JOURNEY" && run.state === "CONFIRMED") {
      run.state = "EN_ROUTE";
      run.rosterLocked = true;
    } else if (body.action === "ARRIVE" && run.state === "EN_ROUTE") {
      run.state = "ARRIVED";
      run.meetingPointConfirmed = body.meetingPoint ?? "Gate 2";
      this.state.revision += 1;
      for (const gid of run.groupIds) {
        const g = this.state.groups[gid];
        if (g.meetingPoint === run.meetingPointConfirmed) {
          g.readinessState = "VEHICLE_AT_MEETING_POINT";
          this.state.inboxByGroup[gid].unshift({
            logicalMessageId: `101:rev${this.state.revision}:${gid}:ARRIVED`,
            revision: this.state.revision,
            changeKind: "DRIVER_ARRIVED",
            messageKey: "guest.status.approach_meeting_point",
            createdAt: new Date().toISOString(),
            meetingPoint: g.meetingPoint,
            vehicleLabel: run.vehicleLabel,
            registration: run.registration,
            approachInstruction: true,
          });
        }
      }
      run.version += 1;
      this.state.lastSyncAt = new Date().toISOString();
      const view = this.projectDriver(session.actorId);
      this.state.seenIdempotency[body.idempotencyKey] = view;
      this.persistToStorage();
      return view;
    } else if (body.action === "BOARD_GROUP" && run.state === "ARRIVED" && body.groupId) {
      if (!run.boardedGroupIds.includes(body.groupId)) {
        run.boardedGroupIds.push(body.groupId);
        this.state.groups[body.groupId].readinessState = "PICKED_UP";
      }
      const allResolved = run.groupIds.every(
        (id) => run.boardedGroupIds.includes(id) || run.noShowGroupIds.includes(id)
      );
      if (allResolved) run.state = "PICKED_UP";
    } else if (body.action === "MARK_NO_SHOW" && run.state === "ARRIVED" && body.groupId) {
      if (!run.noShowGroupIds.includes(body.groupId)) {
        run.noShowGroupIds.push(body.groupId);
      }
      run.coordinatorAckRequired = true;
      const allResolved = run.groupIds.every(
        (id) => run.boardedGroupIds.includes(id) || run.noShowGroupIds.includes(id)
      );
      if (allResolved) run.state = "PICKED_UP";
    } else if (body.action === "PICK_UP" && run.state === "ARRIVED") {
      const unresolved = run.groupIds.filter(
        (id) => !run.boardedGroupIds.includes(id) && !run.noShowGroupIds.includes(id)
      );
      if (run.groupIds.length > 1 && unresolved.length > 0) {
        throw new PeopleApiError({
          statusCode: 422,
          code: "UNRESOLVED_GROUPS",
          message: "Board or mark no-show for every group before leaving.",
          retryable: false,
          currentRevision: this.state.revision,
        });
      }
      for (const gid of unresolved) {
        run.boardedGroupIds.push(gid);
        this.state.groups[gid].readinessState = "PICKED_UP";
      }
      run.state = "PICKED_UP";
    } else if (body.action === "COMPLETE" && run.state === "PICKED_UP") {
      if (run.issueStatus === "PENDING_COORDINATOR_ACK" || (run.issueReported && run.coordinatorAckRequired)) {
        throw new PeopleApiError({
          statusCode: 422,
          code: "ISSUE_REQUIRES_COORDINATOR_ACK",
          message: "Coordinator acknowledgment is required before completing.",
          retryable: false,
          currentRevision: this.state.revision,
        });
      }
      run.state = "COMPLETED";
    } else if (body.action === "REPORT_ISSUE") {
      const kind: IssueKind = body.issueKind ?? "OTHER";
      run.issueKind = kind;
      run.issueStatus = "PENDING_COORDINATOR_ACK";
      run.issueReportedAt = new Date().toISOString();
      run.issueReported = body.issueReason?.trim() || kind;
      run.handoffNote =
        body.handoffNote?.trim() ||
        `Onboard groups protected: ${run.boardedGroupIds.join(", ") || "none"}`;
      run.coordinatorAckRequired = true;
      if (kind === "WRONG_GATE") {
        // Clear misleading wrong-gate arrival confirmation & suppress old guest approach instructions
        run.meetingPointConfirmed = null;
        for (const gid of run.groupIds) {
          const g = this.state.groups[gid];
          if (g && g.readinessState === "VEHICLE_AT_MEETING_POINT") {
            g.readinessState = "READY_FOR_PICKUP";
          }
          this.state.inboxByGroup[gid] = (this.state.inboxByGroup[gid] ?? []).map((entry) =>
            entry.changeKind === "DRIVER_ARRIVED" || entry.approachInstruction
              ? { ...entry, suppressed: true, approachInstruction: false, meetingPoint: null }
              : entry
          );
          this.state.inboxByGroup[gid].unshift({
            logicalMessageId: `101:rev${this.state.revision + 1}:${gid}:WRONG_GATE`,
            revision: this.state.revision + 1,
            changeKind: "GATE_UPDATED",
            messageKey: "guest.status.wait_indoors",
            createdAt: new Date().toISOString(),
            approachInstruction: false,
          });
        }
      }
    } else {
      throw new PeopleApiError({
        statusCode: 422,
        code: "INVALID_STATE_TRANSITION",
        message: `Action ${body.action} not allowed from ${run.state}.`,
        retryable: false,
        currentRevision: this.state.revision,
      });
    }

    run.version += 1;
    this.state.revision += 1;
    this.state.lastSyncAt = new Date().toISOString();
    const view = this.projectDriver(session.actorId);
    this.state.seenIdempotency[body.idempotencyKey] = view;
    this.persistToStorage();
    return view;
  }

  async postReadiness(
    session: ScopedSession,
    body: ReadinessRequest,
    options?: RequestOptions
  ): Promise<GuestView> {
    this.checkSignal(options);
    this.syncFromStorage();
    this.assertScenarioAllowsRead(session);
    if (this.state.scenario === "offline") {
      throw new PeopleApiError({
        statusCode: 503,
        code: "OFFLINE",
        message: "Network unavailable; readiness not yet confirmed.",
        retryable: true,
      });
    }
    if (this.state.seenIdempotency[body.idempotencyKey]) {
      return this.state.seenIdempotency[body.idempotencyKey] as GuestView;
    }

    const gid = session.groupId ?? "G1";
    const g = this.state.groups[gid];
    if (!g) {
      throw new PeopleApiError({
        statusCode: 404,
        code: "GROUP_NOT_FOUND",
        message: "Guest group not accessible.",
        retryable: false,
      });
    }
    if (body.expectedRevision !== this.state.revision) {
      throw new PeopleApiError({
        statusCode: 409,
        code: "STALE_VERSION",
        message: "Manifest updated; please review and retry.",
        retryable: false,
        currentRevision: this.state.revision,
      });
    }

    if (body.status === "NEEDS_ASSISTANCE") {
      g.assistanceNeeds = true;
    } else {
      g.readinessState = "READY_FOR_PICKUP";
    }
    this.state.revision += 1;
    this.state.lastSyncAt = new Date().toISOString();
    const view = this.projectGuest(gid);
    this.state.seenIdempotency[body.idempotencyKey] = view;
    this.persistToStorage();
    return view;
  }

  async getInbox(
    session: ScopedSession,
    cursor?: string | null,
    options?: RequestOptions
  ): Promise<InboxResponse> {
    this.checkSignal(options);
    this.syncFromStorage();
    this.assertScenarioAllowsRead(session);
    const gid = session.groupId ?? "G1";
    const allItems = [...(this.state.inboxByGroup[gid] ?? [])];
    const offset = cursor ? Math.max(0, Number.parseInt(cursor, 10) || 0) : 0;
    const pageSize = 2;
    const page = allItems.slice(offset, offset + pageSize);
    const nextCursor = offset + pageSize < allItems.length ? String(offset + pageSize) : null;
    return {
      items: page,
      nextCursor,
      isMock: true,
    };
  }

  async getArrivalHealth(
    _session?: ScopedSession,
    options?: RequestOptions
  ): Promise<ArrivalHealthItem[]> {
    this.checkSignal(options);
    this.syncFromStorage();
    const sc = this.state.scenario;
    const manual = sc === "manual_override";
    const stale = sc === "offline" || this.state.offlinePendingReconcile;
    const fogDelay = (this.state.delayAppliedMin ?? 0) > 0;

    let trainItem: ArrivalHealthItem = {
      arrivalId: "T1",
      mode: "TRAIN",
      source: "MOCK_TRAIN_API",
      providerName: "railradar",
      state: stale ? "DEGRADED" : fogDelay ? "DEGRADED" : "MOCK_ONLY",
      serviceNumber: "12301 · Rajdhani (Mehta)",
      status: fogDelay ? `DELAYED +${this.state.delayAppliedMin}m (Fog)` : "DELAYED",
      reliability: stale ? "STALE" : "MEDIUM",
      ageMinutes: stale ? 42 : 4,
      etaIso: fogDelay ? "2026-12-19T06:30:00+05:30" : "2026-12-19T05:45:00+05:30",
      earliestIso: fogDelay ? "2026-12-19T06:20:00+05:30" : "2026-12-19T05:35:00+05:30",
      latestIso: fogDelay ? "2026-12-19T06:40:00+05:30" : "2026-12-19T05:55:00+05:30",
      isHeuristic: true,
      retryAfterSec: null,
      quotaRemaining: 498,
      feedConflict: false,
      manualRecoveryRecommended: stale,
      manualOverride: manual
        ? {
            reason: "Station master confirmed platform 4",
            expiresAt: "2026-12-19T06:15:00+05:30",
            estimatedAt: "2026-12-19T05:45:00+05:30",
          }
        : null,
      healthy: true,
      isMock: true,
    };

    let flightItem: ArrivalHealthItem = {
      arrivalId: "F1",
      mode: "FLIGHT",
      source: "MOCK_FLIGHT_API",
      providerName: "aviationstack",
      state: stale ? "RATE_LIMITED" : "MOCK_ONLY",
      serviceNumber: "AI-801 · DEL T3 (Kapoor)",
      status: stale ? "UNKNOWN" : "DELAYED",
      reliability: stale ? "UNKNOWN" : "HIGH",
      ageMinutes: stale ? null : 2,
      etaIso: stale ? null : "2026-12-19T05:50:00+05:30",
      earliestIso: stale ? null : "2026-12-19T05:44:00+05:30",
      latestIso: stale ? null : "2026-12-19T05:56:00+05:30",
      isHeuristic: true,
      retryAfterSec: stale ? 60 : null,
      quotaRemaining: stale ? 0 : 88,
      feedConflict: false,
      manualRecoveryRecommended: stale,
      manualOverride: null,
      healthy: !stale,
      errorMessage: stale ? "Flight feed rate-limited; train feed remains active." : null,
      isMock: true,
    };

    if (sc === "fault_auth_401") {
      trainItem = {
        ...trainItem,
        state: "AUTH_ERROR",
        status: "UNKNOWN",
        reliability: "UNKNOWN",
        etaIso: null,
        earliestIso: null,
        latestIso: null,
        quotaRemaining: null,
        manualRecoveryRecommended: true,
        healthy: false,
        errorMessage: "Train API credentials invalid or expired (401); check Secret Manager.",
      };
      flightItem = {
        ...flightItem,
        state: "HEALTHY",
        healthy: true,
      };
    } else if (sc === "fault_rate_limit_429") {
      trainItem = {
        ...trainItem,
        state: "HEALTHY",
        reliability: "HIGH",
        ageMinutes: 2,
        quotaRemaining: 495,
        healthy: true,
      };
      flightItem = {
        ...flightItem,
        state: "RATE_LIMITED",
        status: "UNKNOWN",
        reliability: "UNKNOWN",
        ageMinutes: null,
        etaIso: null,
        earliestIso: null,
        latestIso: null,
        retryAfterSec: 120,
        quotaRemaining: 0,
        manualRecoveryRecommended: true,
        healthy: false,
        errorMessage: "Flight provider rate limit reached (429); cooling down for 120s.",
      };
    } else if (sc === "fault_5xx_circuit_open") {
      trainItem = {
        ...trainItem,
        state: "CIRCUIT_OPEN",
        status: "UNKNOWN",
        reliability: "UNKNOWN",
        etaIso: null,
        earliestIso: null,
        latestIso: null,
        retryAfterSec: 90,
        manualRecoveryRecommended: true,
        healthy: false,
        errorMessage: "Train upstream 503 timeout threshold exceeded; circuit breaker open.",
      };
      flightItem = {
        ...flightItem,
        state: "HEALTHY",
        reliability: "HIGH",
        ageMinutes: 3,
        quotaRemaining: 85,
        healthy: true,
      };
    } else if (sc === "fault_diversion_and_terminal_change") {
      trainItem = {
        ...trainItem,
        state: "HEALTHY",
        reliability: "HIGH",
        ageMinutes: 2,
        quotaRemaining: 497,
        healthy: true,
      };
      flightItem = {
        ...flightItem,
        state: "DEGRADED",
        status: "DIVERTED · Terminal changed T3 -> T2",
        reliability: "LOW",
        ageMinutes: 5,
        etaIso: "2026-12-19T06:25:00+05:30",
        earliestIso: "2026-12-19T06:15:00+05:30",
        latestIso: "2026-12-19T06:35:00+05:30",
        feedConflict: true,
        manualRecoveryRecommended: true,
        manualOverride: {
          reason: "Diversion confirmed; shifted to DEL Terminal 2 (not arrived)",
          expiresAt: "2026-12-19T07:15:00+05:30",
          estimatedAt: "2026-12-19T06:25:00+05:30",
        },
        healthy: true,
      };
    }

    return [trainItem, flightItem];
  }
}

export const defaultMockPeopleClient = new MockPeopleApi();
