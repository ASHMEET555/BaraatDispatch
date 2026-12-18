import type { Alternative, Replay } from './simulator'

// Use measured limits and retain a distinct label for viable unselected runs.
function describe(option: Alternative) {
  const wait = Number(option.waitMin.toFixed(2))
  switch (option.reason) {
    case 'WAIT_LIMIT': return wait < 0
      ? `Departs ${Math.abs(wait)} min before the group is ready`
      : `${wait} min wait exceeds the ${option.maxWaitMin} min limit`
    case 'SEAT_CAPACITY': return `Needs ${option.seatsNeeded} seats, ${option.seatsAvailable} available`
    case 'BAG_CAPACITY': return `Needs ${option.bagsNeeded} bag spaces, ${option.bagsAvailable} available`
    case 'ACCESSIBILITY': return 'Cab does not meet the group’s accessibility requirement'
    case 'DRIVER_LOCKED': return 'Driver roster is locked'
    case 'CAB_UNAVAILABLE': return 'Cab is unavailable'
    case 'DEPARTURE_PASSED': return 'Departure has passed'
    case 'ROUTE_MISMATCH': return 'Pickup or destination differs'
    case 'OVERLAP': return 'Cab or driver already reserved'
    default: return option.reason?.toLowerCase().replaceAll('_', ' ')
      ?? `${wait} min wait, ${option.seatsNeeded} of ${option.seatsAvailable} seats, ${option.bagsNeeded} of ${option.bagsAvailable} bag spaces`
  }
}

export function DecisionEvidence({result, cabName, groupName}: {
  result: Replay
  cabName: (id: string) => string
  groupName: (id: string) => string
}) {
  return <details>
    <summary>Review decision evidence</summary>
    <p>Fixture event <code>{result.eventId}</code> · {result.scope.replaceAll('-', ' ')} search</p>
    {result.scope === 'local-fallback' && <p>The wider search did not finish. The published local repair retains its escalations.</p>}
    <ol>{result.history.map((attempt, index) => <li key={index}>
      {attempt.actor} attempted revision {attempt.baseRevision}.
      {attempt.resultingRevision === null
        ? ` No write. Observed revision ${attempt.observedRevision}.`
        : ` Committed revision ${attempt.resultingRevision}.`}
      {attempt.solverStatus && ` Solver: ${attempt.solverStatus.toLowerCase()}.`}
    </li>)}</ol>
    {Object.keys(result.decisions).length > 0 &&
      <p>Alternatives hold the other groups in their published pickups.</p>}
    {Object.entries(result.decisions).map(([group, options]) => <section key={group}>
      <h3>{groupName(group)}</h3>
      <ul>{options.map(option => <li key={option.runId}>
        <strong>{cabName(option.runId)}</strong> · {option.outcome.toLowerCase().replaceAll('_', ' ')} · {describe(option)}
      </li>)}</ul>
    </section>)}
  </details>
}
