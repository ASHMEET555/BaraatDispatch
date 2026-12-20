import {useEffect, useState, type FormEvent} from 'react'
import {workspaceAction} from './wedding-api'
import {indianTime, journeyKey, pickupTime, type ChangeKind, type Family, type Wedding} from './wedding-plan'

type Observation = {status: string; checked: string; eta: string | null}
type Feed = {observation?: Observation | null; message: string; source: string}
const kinds: ChangeKind[] = ['Delay','Early arrival','Cancellation','Diversion','Gate change','Override']

export function WorkspaceArrivals({wedding, connected, update}: {wedding: Wedding; connected: boolean; update: (next: Wedding) => Promise<void>}) {
  const journeys = new Map<string, Family[]>()
  for (const family of wedding.families) {
    const key = journeyKey(wedding,family)
    journeys.set(key,[...(journeys.get(key) ?? []), family])
  }
  return <div className="journeys">{[...journeys].map(([key, families]) =>
    <Journey key={key} identity={key} wedding={wedding} families={families} connected={connected} update={update}/>)}</div>
}

function Journey({identity, wedding, families, connected, update}: {
  identity: string; wedding: Wedding; families: Family[]; connected: boolean; update: (next: Wedding) => Promise<void>
}) {
  const key = 'baraat.arrival:' + wedding.id + ':' + identity
  const [feed,setFeed] = useState<Feed | null>(() => {
    try { const value = JSON.parse(localStorage.getItem(key) ?? 'null'); return value && {...value,source:'Saved observation'} }
    catch {return null}
  })
  const [message,setMessage] = useState('')
  const [busy,setBusy] = useState(false)
  const family = families[0]
  const current = wedding.disruptions?.[identity]
  const [kind,setKind] = useState<ChangeKind>('Delay')
  const [mode,service,date,hub] = identity.split('|')
  useEffect(() => {
    if (!import.meta.env.DEV) return
    const controller = new AbortController()
    fetch('/__arrival_snapshot',{signal:controller.signal,cache:'no-store'}).then(async response=>{
      if (!response.ok) return
      const snapshot = await response.json()
      const row = snapshot.feeds?.map((item: {mode:string; observation: unknown})=>item.mode === mode.toUpperCase() ? item.observation : null)
        .find((item: {serviceNumber:string;serviceDate:string;destination:string} | null)=>item?.serviceNumber===service && item.serviceDate===date && item.destination===hub)
      if (row) setFeed(existing=>existing ?? {source:'Saved provider observation',message:'',observation:{status:row.status,checked:row.observedAt ?? snapshot.capturedAt,eta:row.estimatedAt ?? null}})
    }).catch(()=>{})
    return ()=>controller.abort()
  }, [mode,service,date,hub])
  async function check() {
    setBusy(true)
    try {
      const next: Feed = connected ? await workspaceAction<Feed>(wedding.id,'arrival-check',{actor:family.id})
        : await fetch('/__workspace_arrival?'+new URLSearchParams({mode,service,date,hub}),{method:'POST'}).then(response=>response.json())
      if (next.observation) { setFeed(next); localStorage.setItem(key, JSON.stringify(next)) }
      setMessage(next.message)
    } catch (error) {setMessage((error as Error).message)}
    finally {setBusy(false)}
  }
  async function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const reason = String(data.get('reason') ?? '').trim()
    const gate = String(data.get('gate') ?? '').trim()
    const time = String(data.get('eta') ?? '')
    if (!reason || (kind === 'Gate change' && !gate)) return setMessage('Enter the reason and the new gate when changing gates.')
    await commit(kind,time ? indianTime(time) : null,gate,reason)
  }
  async function commit(next: ChangeKind, eta: number | null, gate: string, reason: string) {
    setBusy(true)
    try {
      await update({...wedding, disruptions:{...wedding.disruptions,[identity]:{kind:next === "Gate change" && current ? current.kind : next,eta:next === "Gate change" ? current?.eta ?? null : eta,gate:gate || current?.gate || "",reason,at:Date.now()}}})
      setMessage('Pickup plan updated.')
    } catch (error) {setMessage((error as Error).message)}
    finally {setBusy(false)}
  }
  const observed = feed?.observation
  const proposed = observed?.status === 'CANCELLED' ? 'Cancellation' : observed?.status === 'DIVERTED' ? 'Diversion'
    : observed?.eta && Date.parse(observed.eta) !== indianTime(family.arrival)
      ? Date.parse(observed.eta) < indianTime(family.arrival) ? 'Early arrival' : 'Delay' : undefined
  return <article className="journey">
    <header><strong>{family.mode} · {service}</strong><span>{hub || (family.mode === 'Train' ? wedding.station : wedding.airport)}</span></header>
    <p>{pickupTime(indianTime(family.arrival))} IST · {families.reduce((sum,item) => sum + item.people,0)} guests · {families.map(item => item.name).join(', ')}</p>
    <p>{observed ? `${feed?.source} · ${observed.status.replaceAll('_',' ').toLowerCase()} · ${pickupTime(Date.parse(observed.checked))}` : 'Scheduled'} · {family.mode === 'Train' ? 'RailRadar' : 'Aviationstack'}</p>
    {observed?.eta && <p>Provider arrival estimate {pickupTime(Date.parse(observed.eta))} IST</p>}
    {(connected || import.meta.env.DEV) && <button disabled={busy} onClick={check}>Check live status</button>}
    {!connected && !import.meta.env.DEV && <p>Connect a saved AWS workspace for provider checks.</p>}
    {current && <p><strong>{current.kind}</strong> · {current.reason} · {pickupTime(current.at)} IST</p>}
    {proposed && observed && <button disabled={busy} className="secondary" onClick={() =>
      commit(proposed, observed.eta ? Date.parse(observed.eta) : null,'',`${family.mode === 'Train' ? 'RailRadar' : 'Aviationstack'} observation`)}>Apply provider update</button>}
    <details><summary>Record a schedule change</summary>
      <form className="builder-form" onSubmit={apply}>
        <label>Change<select value={kind} onChange={e=>setKind(e.target.value as ChangeKind)}>{kinds.map(value=><option key={value}>{value}</option>)}</select></label>
        <label>Updated arrival (IST)<input name="eta" type="datetime-local" required={kind === 'Delay' || kind === 'Early arrival'}/></label>
        <label>New pickup gate<input name="gate" maxLength={100}/></label>
        <label>Reason<input name="reason" required maxLength={100}/></label>
        <button disabled={busy}>Update pickup plan</button>
      </form>
    </details>
    <p role="status">{message}</p>
  </article>
}
