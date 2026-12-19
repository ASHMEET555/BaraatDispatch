import { useEffect, useState } from 'react'
import { ArrivalHealth, type MockPeopleApi, type MockScenario } from './people'

type Snapshot = ReturnType<MockPeopleApi['getCoordinatorSnapshot']>
type DemoRun = Snapshot['runs'][number]

const feedScenarios = [
  ['normal', 'Normal feeds'],
  ['fault_auth_401', 'Train authorization failure'],
  ['fault_rate_limit_429', 'Flight rate limit'],
  ['fault_5xx_circuit_open', 'Train service outage'],
  ['fault_diversion_and_terminal_change', 'Diversion / terminal change'],
] as const satisfies ReadonlyArray<readonly [MockScenario, string]>

const ist = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit',
})
const readable = (value: string) => value.toLowerCase().replaceAll('_', ' ')

function canChangeRoster(run: DemoRun | undefined) {
  return run && !run.rosterLocked && (run.state === 'ASSIGNED' || run.state === 'CONFIRMED')
}

function canReplayDelay(snapshot: Snapshot) {
  const source = snapshot.runs.find(run => run.runId === 'R1')
  const target = snapshot.runs.find(run => run.runId === 'R2')
  return snapshot.delayAppliedMin === 0 && source?.groupIds.includes('G2')
    && canChangeRoster(source) && canChangeRoster(target)
}

export function DemoBoard({transport}: {transport: MockPeopleApi}) {
  const [snapshot, setSnapshot] = useState(() => transport.getCoordinatorSnapshot())
  const [feedScenario, setFeedScenario] = useState<MockScenario>('normal')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    // The people mock persists writes so other tabs can refresh the same wedding.
    const refresh = () => setSnapshot(transport.getCoordinatorSnapshot())
    window.addEventListener('storage', refresh)
    window.addEventListener('focus', refresh)
    return () => {
      window.removeEventListener('storage', refresh)
      window.removeEventListener('focus', refresh)
    }
  }, [transport])

  function applyDelay() {
    const latest = transport.getCoordinatorSnapshot()
    if (!canReplayDelay(latest)) {
      setSnapshot(latest)
      setNotice('The delay is already applied or a roster has started. Open Planner replay to inspect race outcomes.')
      return
    }
    transport.simulateDelayProposal(45)
    setSnapshot(transport.getCoordinatorSnapshot())
    setNotice('Applied the demo fog delay. Mehta moved to Cab 02.')
  }

  function reset(scenario: MockScenario) {
    if (scenario === 'normal') transport.resetMockState()
    else transport.setScenario(scenario)
    setSnapshot(transport.getCoordinatorSnapshot())
    setFeedScenario(scenario)
    setNotice('Local demo reset. Open views will refresh from the shared fixture.')
  }

  function recordHandoff(runId: string) {
    const latest = transport.getCoordinatorSnapshot()
    const active = latest.runs.find(run => run.runId === runId)
    const relief = latest.runs.find(run => run.runId === 'R2')
    if (!active?.coordinatorAckRequired || runId !== 'R1' || !relief || !canChangeRoster(relief)) {
      setSnapshot(latest)
      setNotice('The issue no longer has an available demo handoff to Cab 02.')
      return
    }
    transport.simulateCoordinatorAckAndHandoff(active.runId, relief.runId, relief.cabId, 'Coordinator recorded the fixture handoff.')
    setSnapshot(transport.getCoordinatorSnapshot())
    setNotice('Recorded the demo handoff for Cab 01.')
  }

  return <main className="app-main">
    <div className="heading">
      <div>
        <p className="eyebrow">Wedding {snapshot.weddingId}</p>
        <h1>Pickup timeline</h1>
        <p>Follow the same local schedule in the coordinator, driver, and guest views.</p>
      </div>
      <span className="revision" aria-live="polite">Revision {snapshot.revision}</span>
    </div>

    <div className="sim-controls">
      <button type="button" disabled={!canReplayDelay(snapshot)} onClick={applyDelay}>Apply +45 min fog delay</button>
      <button type="button" className="secondary" onClick={() => reset('normal')}>Reset demo</button>
      <a className="replay-link" href="/simulator">Explore planner scenarios</a>
    </div>
    <div role="status" className="demo-notice">{notice}</div>

    <section className="run-board" aria-label="Cab schedule">
      {snapshot.runs.map(run => <article className="run-card" key={run.runId} aria-label={run.cabId}>
        <header>
          <h2>{run.cabId}</h2>
          <span className={run.state === 'ARRIVED' || run.state === 'COMPLETED' ? 'run-state success' : 'run-state'}>
            {readable(run.state)}
          </span>
        </header>
        <p><strong>{ist.format(new Date(run.departure))} IST</strong> · {run.meetingPointConfirmed ?? run.origin} → {run.destination}</p>
        {run.rosterLocked && <p className="locked-label">Roster locked</p>}
        <ul className="run-groups">
          {snapshot.groups.filter(group => run.groupIds.includes(group.groupId)).map(group => <li key={group.groupId}>
            <strong>{group.familyName}</strong>
            <span>{group.meetingPoint} · {readable(group.readinessState)}</span>
          </li>)}
        </ul>
        {run.coordinatorAckRequired && <p className="locked-label">Issue: {run.issueKind ? readable(run.issueKind) : 'reported'}</p>}
        {run.runId === 'R1' && run.coordinatorAckRequired &&
          canChangeRoster(snapshot.runs.find(candidate => candidate.runId === 'R2')) &&
          <button className="secondary" type="button" onClick={() => recordHandoff(run.runId)}>Record demo handoff to Cab 02</button>}
        {run.handoffNote && <p>{run.handoffNote}</p>}
      </article>)}
    </section>

    <section className="feed-section" aria-labelledby="feed-heading">
      <h2 id="feed-heading">Arrival feeds</h2>
      <ArrivalHealth key={snapshot.scenario} transport={transport} />
      <form className="sim-controls" onSubmit={event => {event.preventDefault(); reset(feedScenario)}}>
        <label>Feed fixture <select value={feedScenario}
          onChange={event => {
            const scenario = feedScenarios.find(([id]) => id === event.currentTarget.value)
            if (scenario) setFeedScenario(scenario[0])
          }}>
          {feedScenarios.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select></label>
        <button className="secondary" type="submit">Reset demo with feed fixture</button>
      </form>
    </section>
  </main>
}
