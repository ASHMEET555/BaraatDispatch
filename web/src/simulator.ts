import type { Board } from './shell'

export const scenarios = {
  delay: '45-minute delay',
  fog: 'Dense fog (+160 min)',
  minor: 'Minor delay (+8 min)',
  breakdown: 'Cab 01 breakdown',
  'extra-family': 'Unexpected family',
  stale: 'Stale telemetry',
  luggage: 'Extra luggage',
  'driver-first': 'Race: driver starts first',
  'planner-first': 'Race: planner commits first',
  duplicate: 'Duplicate delay event',
} as const

export type Scenario = keyof typeof scenarios
export interface Alternative {
  runId: string
  outcome: 'SELECTED' | 'BLOCKED' | 'NOT_SELECTED'
  reason: string | null
  waitMin: number
  maxWaitMin: number
  seatsNeeded: number
  seatsAvailable: number
  bagsNeeded: number
  bagsAvailable: number
}

export interface Replay {
  board: Board
  eventId: string
  history: {
    actor: string; outcome: string; baseRevision: number; resultingRevision: number | null
    observedRevision: number; solverStatus: string | null
  }[]
  decisions: Record<string, Alternative[]>
  changes: {groupId: string; previous: string | null; current: string | null; reason: string | null}[]
  escalations: {groupId: string; name: string; seats: number; bags: number; deadline: string; rejections: Record<string, string>}[]
  scope: string
  durationMs: number
}

export async function replayScenario(scenario: Scenario): Promise<Replay> {
  const response = await fetch('/__dispatch_fixture/' + scenario, {cache: 'no-store'})
  if (!response.ok) throw new Error('Simulator unavailable. Try again.')
  return response.json()
}
