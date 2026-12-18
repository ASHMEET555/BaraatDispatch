import type { ComponentType } from 'react'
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
  if (location.pathname === '/driver') return <slots.DriverPage />
  if (location.pathname === '/guest') return <slots.GuestPage />
  const start = Date.parse(board.clock)
  const time = new Intl.DateTimeFormat('en-GB', {timeZone: board.timezone, hour:'2-digit', minute:'2-digit'})
  return <><h1>Wedding {board.weddingId} · Pickup timeline</h1>
    <p>{board.origin} → {board.destination} · {time.format(start)} IST · Revision {board.revision}</p>
    <slots.ArrivalHealth />
    {board.runs.map(run => {
      const minutes = (Date.parse(run.departure) - start) / 60000
      const names = run.groupIds.map(id => board.groups.find(g => g.groupId === id)?.name)
      return <section key={run.runId}><h2>{run.cabId}</h2>
        <div className="track"><div className="pickup" style={{marginLeft: minutes / 180 * 100 + '%'}}>
          <strong>{time.format(Date.parse(run.departure))}</strong> · {names.join(', ')}
        </div></div></section>
    })}
  </>
}
