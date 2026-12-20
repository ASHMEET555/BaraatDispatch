export type Cab = {id: string; name: string; driver: string; seats: number; bags: number; accessible: boolean; available: string}
export type Family = {id: string; name: string; people: number; bags: number; priority: boolean; accessible: boolean; wait: number; mode: 'Train' | 'Flight'; service: string; serviceDate?: string; hub?: string; arrival: string; gate: string}
export type Desk = {id: string; name: string; post: string; phone: string}
export type Hub = string
export type Point = [number, number]
export type ChangeKind = 'Delay' | 'Early arrival' | 'Cancellation' | 'Diversion' | 'Gate change' | 'Override'
export type Disruption = {kind: ChangeKind; eta: number | null; gate: string; reason: string; at: number}
export type Wedding = {id: string; name: string; city: string; hotel: string; station: string; airport: string; trainMinutes: number; flightMinutes: number; cabs: Cab[]; families: Family[]; desks: Desk[]; points?: Partial<Record<Hub, Point>>; hubs?: Record<string,{name:string;minutes:number}>; disruptions?: Record<string, Disruption>}
export type Pickup = {cab: string; families: string[]; mode: Family['mode']; hub: string; gate: string; at: number; drop: number}
export const newWedding = (): Wedding => ({id: crypto.randomUUID(), name: '', city: '', hotel: '', station: '', airport: '', trainMinutes: 35, flightMinutes: 60, cabs: [], families: [], desks: []})
const minute = 60_000
export const indianTime = (value: string) => Date.parse(value + '+05:30')
export const pickupTime = (at: number) => new Intl.DateTimeFormat('en-IN', {timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short'}).format(at)

export const hubName = (wedding:Wedding, hub:string) => wedding.hubs?.[hub]?.name ?? (hub === 'Train' ? wedding.station : hub === 'Flight' ? wedding.airport : hub === 'Hotel' ? wedding.hotel : hub)
export function journeyKey(wedding: Wedding, family: Family) {
  const hub = hubName(wedding,family.hub ?? family.mode).trim().toUpperCase()
  const code = hub.match(/\(([A-Z]{2,5})\)/)?.[1] ?? (/^[A-Z]{2,5}$/.test(hub) ? hub : '')
  return [family.mode, family.service.replace(/[\s-]+/g, '').toUpperCase(), family.serviceDate || family.arrival.slice(0,10), code].join('|')
}

// Keep families together and reserve a return trip before reusing a cab.
export function buildItinerary(wedding: Wedding) {
  const pickups: Pickup[] = []
  const unassigned: Family[] = []
  const updateFor = (family: Family) => wedding.disruptions?.[journeyKey(wedding, family)]
  const readyAt = (family: Family) => (updateFor(family)?.eta ?? indianTime(family.arrival)) + 10 * minute
  const families = [...wedding.families].sort((a, b) =>
    readyAt(a) + a.wait * minute - (readyAt(b) + b.wait * minute) ||
    Number(b.priority) - Number(a.priority) || a.id.localeCompare(b.id))
  for (const original of families) {
    const update = updateFor(original)
    if (update?.kind === 'Cancellation' || update?.kind === 'Diversion') {
      unassigned.push(original)
      continue
    }
    const family = {...original, gate: update?.gate || original.gate}
    const ready = readyAt(family)
    const hub = family.hub ?? family.mode
    const duration = (wedding.hubs?.[hub]?.minutes ?? (family.mode === 'Train' ? wedding.trainMinutes : wedding.flightMinutes)) * minute
    const candidates = wedding.cabs.flatMap(cab => {
      if (cab.seats < family.people || cab.bags < family.bags || (family.accessible && !cab.accessible)) return []
      const runs = pickups.filter(run => run.cab === cab.id)
      const last = runs.at(-1)
      const at = Math.max(ready, last ? last.drop + duration : indianTime(cab.available))
      const pool = runs.find(run => {
        if (run.hub !== hub || run.mode !== family.mode || run.gate !== family.gate || run.at < ready || run.at > ready + family.wait * minute) return false
        const onboard = wedding.families.filter(item => run.families.includes(item.id))
        return onboard.reduce((total, item) => total + item.people, family.people) <= cab.seats &&
          onboard.reduce((total, item) => total + item.bags, family.bags) <= cab.bags
      })
      const departure = pool?.at ?? at
      return departure <= ready + family.wait * minute ? [{cab, departure, pool}] : []
    }).sort((a, b) => a.departure - b.departure || Number(Boolean(b.pool)) - Number(Boolean(a.pool)) ||
      Number(a.cab.accessible) - Number(b.cab.accessible) || a.cab.id.localeCompare(b.cab.id))
    const choice = candidates[0]
    if (choice?.pool) choice.pool.families.push(family.id)
    else if (choice) pickups.push({cab: choice.cab.id, families: [family.id], mode: family.mode, hub, gate: family.gate, at: choice.departure, drop: choice.departure + duration})
    else unassigned.push(family)
  }
  return {pickups: pickups.sort((a, b) => a.at - b.at), unassigned}
}
