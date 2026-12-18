/// <reference types="vite/client" />

import { useState, type ComponentType } from 'react'
import { replayScenario, scenarios, type Replay, type Scenario } from './simulator'
import { DecisionEvidence } from './decision-evidence'
import fixture from '../../contracts/v1/wedding-101.json'

export type Board = Omit<typeof fixture, 'runs' | 'cabs'> & {
  runs: (typeof fixture.runs[number] & {state?: string})[]
  cabs: (typeof fixture.cabs[number] & {available?: boolean})[]
}
export interface Transport { loadBoard(weddingId: string): Promise<Board> }
export interface Slots {
  DriverPage: ComponentType
  GuestPage: ComponentType
  ArrivalHealth: ComponentType
}

// Each consumer receives an independent copy of the synthetic board.
export const demoTransport: Transport = {
  async loadBoard(id) {
    if (id !== fixture.weddingId) throw new Error('Unknown fixture')
    return structuredClone(fixture)
  }
}
export const demoSlots: Slots = {
  DriverPage: () => <h1>Driver fixture placeholder</h1>,
  GuestPage: () => <h1>Guest fixture placeholder</h1>,
  ArrivalHealth: () => <small>Simulated arrivals</small>
}

export function Shell({board, slots}: {board: Board; slots: Slots}) {
  const [scenario, setScenario] = useState<Scenario>('delay')
  const [result, setResult] = useState<Replay>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (location.pathname === '/driver') return <slots.DriverPage />
  if (location.pathname === '/guest') return <slots.GuestPage />
  const canReplay = import.meta.env.DEV && board.weddingId === fixture.weddingId && board.revision === fixture.revision
  const current = result?.board ?? board
  const start = Date.parse(board.clock)
  const time = new Intl.DateTimeFormat('en-GB', {timeZone: board.timezone, hour: '2-digit', minute: '2-digit'})
  const cabName = (id: string | null) => current.runs.find(run => run.runId === id)?.cabId ?? 'Unassigned'
  const groupName = (id: string) => current.groups.find(group => group.groupId === id)?.name ?? id

  async function runReplay() {
    setBusy(true)
    setError('')
    setResult(undefined)
    try {
      setResult(await replayScenario(scenario))
    } catch {
      setError('Simulator unavailable. Check that the local Vite server and Python are running.')
    } finally {
      setBusy(false)
    }
  }

  return <>
    <header className="masthead"><strong>BaraatDispatch</strong><slots.ArrivalHealth /></header>
    <div className="heading">
      <div><p>Coordinator · Wedding {board.weddingId}</p><h1>Pickup timeline</h1>
        <p>{board.origin} → {board.destination} · {time.format(start)} IST · Revision {current.revision}</p>
      </div>
    </div>
    {canReplay && <div className="sim-controls">
      <label>Simulation <select disabled={busy} value={scenario} onChange={event => setScenario(event.target.value as Scenario)}>
        {Object.entries(scenarios).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select></label>
      <button type="button" disabled={busy} onClick={runReplay}>{busy ? 'Running…' : 'Run simulation'}</button>
      <button type="button" className="secondary" disabled={busy || (!result && !error)}
        onClick={() => { setResult(undefined); setError('') }}>Reset</button>
    </div>}
    <div className="schedule">
      {current.runs.map(run => {
        const minutes = (Date.parse(run.departure) - start) / 60000
        const oldRun = board.runs.find(item => item.runId === run.runId)
        const changed = !!result && run.groupIds.join(',') !== oldRun?.groupIds.join(',')
        const unavailable = current.cabs.some(cab => cab.cabId === run.cabId && cab.available === false)
        return <section key={run.runId}><h2>{run.cabId}</h2>
          <div className="track"><div className={changed ? 'pickup changed' : 'pickup'} style={{marginLeft: minutes / 180 * 100 + '%'}}>
            <strong>{time.format(Date.parse(run.departure))}</strong> · {unavailable ? 'Unavailable' : run.groupIds.map(groupName).join(', ') || 'Available'}
            {run.state === 'EN_ROUTE' && ' · Locked'}
          </div></div></section>
      })}
    </div>
    <div>
      <div role="status" aria-atomic="true">
        {error || (busy ? 'Running simulation…' : result
          ? `Replay complete. Revision ${current.revision}. ${result.changes.length} assignment changes. ${result.escalations.length} groups need a pickup.`
          : '')}
      </div>
      {result && <section className="decision">
        <h2>Simulation history</h2>
        <p>{result.changes.length} assignment changes · {result.escalations.length} groups need a pickup · {result.durationMs} ms local replay</p>
        <ol>{result.history.map(({actor, outcome}, index) => <li key={index}>{actor} · {outcome.toLowerCase().replaceAll('_', ' ')}</li>)}</ol>
        {result.changes.map(change => <p key={change.groupId}>
          {groupName(change.groupId)} · {cabName(change.previous)} → {cabName(change.current)}
          {change.reason && <> · {change.reason.toLowerCase().replaceAll('_', ' ')}</>}
        </p>)}
        {result.escalations.map(item => <p key={item.groupId}>
          <strong>{item.name}</strong> needs {item.seats} seats and {item.bags} bag spaces by {time.format(Date.parse(item.deadline))} IST.
          {Object.entries(item.rejections).map(([run, reason]) => <span key={run}> {cabName(run)}: {reason.toLowerCase().replaceAll('_', ' ')}.</span>)}
        </p>)}
        <DecisionEvidence result={result} cabName={cabName} groupName={groupName} />
      </section>}
    </div>
  </>
}
