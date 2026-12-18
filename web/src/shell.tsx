import { useState, type ComponentType } from 'react'
import repair from './repair-preview.json'
import fixture from '../../contracts/v1/wedding-101.json'

export type Board = typeof fixture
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

export function Shell({board, slots}: {board: Board, slots: Slots}) {
  const [preview, setPreview] = useState(false)
  if (location.pathname === '/driver') return <slots.DriverPage />
  if (location.pathname === '/guest') return <slots.GuestPage />
  const start = Date.parse(board.clock)
  const time = new Intl.DateTimeFormat('en-GB', {timeZone: board.timezone, hour:'2-digit', minute:'2-digit'})
  const assignments: Record<string, string[]> = repair.assignments
  const canPreview = board.weddingId === '101' && board.revision === repair.baseRevision
  const showRepair = canPreview && preview
  return <>
    <header className="masthead"><strong>BaraatDispatch</strong><slots.ArrivalHealth /></header>
    <div className="heading">
      <div><p>Coordinator · Wedding {board.weddingId}</p><h1>Pickup timeline</h1>
        <p>{board.origin} → {board.destination} · {time.format(start)} IST · Revision {board.revision}</p>
      </div>
      {canPreview && <button type="button" aria-pressed={showRepair} onClick={() => setPreview(!showRepair)}>
        {showRepair ? 'Show original schedule' : 'Preview 45-minute delay'}
      </button>}
    </div>
    <div className="schedule">
      {board.runs.map(run => {
        const minutes = (Date.parse(run.departure) - start) / 60000
        const ids = showRepair ? assignments[run.runId] ?? run.groupIds : run.groupIds
        const changed = showRepair && ids.join(',') !== run.groupIds.join(',')
        const names = ids.map(id => board.groups.find(group => group.groupId === id)?.name)
        return <section key={run.runId}><h2>{run.cabId}</h2>
          <div className="track"><div className={changed ? 'pickup changed' : 'pickup'} style={{marginLeft: minutes / 180 * 100 + '%'}}>
            <strong>{time.format(Date.parse(run.departure))}</strong> · {names.join(', ')}
          </div></div></section>
      })}
    </div>
    <div aria-live="polite">
      {showRepair && <p className="decision"><strong>Mehta moves from Cab 01 to Cab 02.</strong> The delayed group is ready at 05:55, after Cab 01 departs. The other three groups keep their pickups. Fixture preview only.</p>}
    </div>
  </>
}
