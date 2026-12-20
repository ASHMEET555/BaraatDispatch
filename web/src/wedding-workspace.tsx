import {useEffect, useState, type FormEvent} from 'react'
import {hasSession, cloudArrival, cloudEnabled, cloudWorkspace, createRoleLink, signIn, type Workspace} from './wedding-api'
import {buildItinerary, newWedding, pickupTime, type Wedding} from './wedding-plan'

const prefix = 'baraat.wedding.'
const steps = ['Wedding details', 'Fleet', 'Families', 'Coordinators', 'Pickup itinerary']
const idFromUrl = new URLSearchParams(location.search).get('wedding')
const storageId = idFromUrl && /^[a-f0-9-]{36}$/.test(idFromUrl) ? idFromUrl : ''
function readSaved(id: string): Workspace | null {
  try { return JSON.parse(localStorage.getItem(prefix + id) || 'null') }
  catch { return null }
}

function Field({label, name, value = '', type = 'text', min, max}: {
  label: string; name: string; value?: string | number; type?: string; min?: number; max?: number
}) {
  return <label>{label}<input required name={name} type={type} defaultValue={value} min={type === 'datetime-local' ? '2000-01-01T00:00' : min} max={type === 'datetime-local' ? '2099-12-31T23:59' : max}
    maxLength={type === 'tel' ? 30 : 100} /></label>
}

export function WeddingWorkspace({workspaceId = storageId, role}: {workspaceId?: string; role?: string} = {}) {
  const [saved, setSaved] = useState<Workspace | null>(() => readSaved(workspaceId))
  const [wedding, setWedding] = useState(() => saved?.wedding ?? {...newWedding(), ...(workspaceId ? {id: workspaceId} : {})})
  useEffect(() => {
    if (workspaceId && saved) {
      localStorage.setItem('baraat.active', workspaceId)
      dispatchEvent(new Event('wedding-selected'))
    }
  }, [workspaceId, saved])
  const [step, setStep] = useState(saved ? 4 : 0)
  const [edit, setEdit] = useState('')
  const [message, setMessage] = useState('')
  const [connected, setConnected] = useState(() => cloudEnabled && hasSession() && sessionStorage.getItem('baraat.cloudWedding') === workspaceId)
  const [cloudRevision, setCloudRevision] = useState(0)
  const [syncedWedding, setSyncedWedding] = useState<Wedding>()
  const [busy, setBusy] = useState(false)
  const [view, setView] = useState(role ?? 'Coordinator')
  const [feedNote,setFeedNote] = useState<Record<string,string>>({})
  async function checkArrival(item: Wedding['families'][number]) {
    const hub = item.mode === 'Train' ? wedding.station : wedding.airport
    const suggested = hub.match(/\(([A-Z]{2,5})\)/)?.[1] ?? (/^[A-Z]{2,5}$/.test(hub) ? hub : '')
    const code = suggested || window.prompt('Enter the destination airport or station code')?.trim().toUpperCase()
    if (!code) return
    const query = new URLSearchParams({mode:item.mode,number:item.service,date:item.arrival.slice(0,10),hub:code})
    const key = 'baraat.feed:'+wedding.id+':'+item.id
    setFeedNote(old => ({...old,[key]:'Checking�'}))
    try {
      const result = connected ? await cloudArrival(wedding.id,item.id,code) : await fetch('/__workspace_arrival?'+query,{method:'POST'}).then(r => r.json())
      const text = result.checked ? result.message+' � Checked '+result.checked : result.message || 'Lookup unavailable.'
      if (result.checked) localStorage.setItem(key+':'+item.service+item.arrival+hub,text)
      setFeedNote(old => ({...old,[key]:text}))
    } catch {setFeedNote(old => ({...old,[key]:'Provider unavailable.'}))}
  }
  const [,refreshJourneys] = useState(0)
  useEffect(() => {
    const update = () => refreshJourneys(n => n + 1)
    window.addEventListener('storage', update)
    return () => window.removeEventListener('storage', update)
  }, [])
  const [actor, setActor] = useState((role === 'Driver' ? wedding.cabs[0]?.id : role === 'Guest' ? wedding.families[0]?.id : '') ?? '')
  const [shareLink, setShareLink] = useState('')
  const [existing] = useState(() => Object.keys(localStorage).filter(key => key.startsWith(prefix))
    .map(key => readSaved(key.slice(prefix.length))).filter((item): item is Workspace => Boolean(item)))
  const {pickups, unassigned} = buildItinerary(wedding)

  useEffect(() => {
    function refresh(event: StorageEvent) {
      if (event.key !== prefix + wedding.id) return
      const latest = readSaved(wedding.id)
      if (latest) {
        if (step === 4 && !connected && wedding === saved?.wedding) {setSaved(latest); setWedding(latest.wedding)}
        else if (!connected) setMessage('Another tab saved this wedding. Reload before saving your edits.')
      }
    }
    addEventListener('storage', refresh)
    return () => removeEventListener('storage', refresh)
  }, [wedding, saved, step, connected])

  useEffect(() => {
    if (!connected || !cloudRevision || step !== 4 || wedding !== syncedWedding || busy) return
    let active = true
    async function refreshCloud() {
      try {
        const latest = await cloudWorkspace(wedding.id)
        if (!active || latest.revision <= cloudRevision) return
        setWedding(latest.wedding); setSyncedWedding(latest.wedding); setCloudRevision(latest.revision)
      } catch {
        // Keep the last cloud revision visible during outages.
      }
    }
    const timer = window.setInterval(refreshCloud, 15_000)
    window.addEventListener('focus', refreshCloud)
    return () => {
      active = false
      window.clearInterval(timer)
      window.removeEventListener('focus', refreshCloud)
    }
  }, [busy, cloudRevision, connected, step, syncedWedding, wedding])

  useEffect(() => {
    if (!connected || !workspaceId || sessionStorage.getItem('baraat.cloudWedding') !== workspaceId) return
    let active = true
    cloudWorkspace(workspaceId).then(next => {
      if (!active) return
      setWedding(next.wedding); setSyncedWedding(next.wedding); setCloudRevision(next.revision); setStep(4)
      if (role === 'Driver') setActor(next.wedding.cabs[0]?.id ?? '')
      if (role === 'Guest') setActor(next.wedding.families[0]?.id ?? '')
    }).catch(error => {if (active) {setConnected(false);setMessage(error.message)}})
    return () => {active = false}
  }, [workspaceId,role,connected])

  function selectStep(value: number) { setEdit(''); setStep(value) }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const string = (key: string) => String(form.get(key) ?? '').trim()
    const number = (key: string) => Number(form.get(key))
    const checked = (key: string) => form.has(key)
    const rowId = edit || crypto.randomUUID()
    const replace = <T extends {id: string},>(rows: T[], row: T) => edit
      ? rows.map(item => item.id === row.id ? row : item) : [...rows, row]
    if (Array.from(form.values()).some(value => typeof value === 'string' && !value.trim())) {
      setMessage('Fill in every field before continuing.')
      return
    }
    if (step === 0) {
      setWedding({...wedding, name: string('name'), city: string('city'), hotel: string('hotel'),
        station: string('station'), airport: string('airport'), trainMinutes: number('trainMinutes'), flightMinutes: number('flightMinutes')})
      selectStep(1)
    }
    if (step === 1) {
      if (wedding.cabs.some(cab => cab.id !== edit && (cab.name.toLowerCase() === string('name').toLowerCase() || cab.driver.toLowerCase() === string('driver').toLowerCase()))) {
        setMessage('Each vehicle and driver needs a distinct label.')
        return
      }
      setWedding({...wedding, cabs: replace(wedding.cabs, {id: rowId, name: string('name'), driver: string('driver'),
        seats: number('seats'), bags: number('bags'), accessible: checked('accessible'), available: string('available')})})
    }
    if (step === 2) setWedding({...wedding, families: replace(wedding.families, {id: rowId, name: string('name'),
      people: number('people'), bags: number('bags'), priority: checked('priority'), accessible: checked('accessible'),
      wait: number('wait'), mode: string('mode') === 'Train' ? 'Train' : 'Flight', service: string('service').toUpperCase(),
      arrival: string('arrival'), gate: string('gate')})})
    if (step === 3) setWedding({...wedding, desks: replace(wedding.desks, {id: rowId, name: string('name'), post: string('post'), phone: string('phone')})})
    event.currentTarget.reset()
    setEdit('')
    setMessage('')
  }

  async function save() {
    setBusy(true)
    try {
      const saveLocal = () => {
        const latest = readSaved(wedding.id)
        if (latest && latest.revision !== saved?.revision) throw Error('This wedding changed in another tab. Reload before saving.')
        const next = {wedding, revision: (latest?.revision ?? 0) + 1}
        localStorage.setItem(prefix + wedding.id, JSON.stringify(next))
        return next
      }
      const next = connected ? await cloudWorkspace(wedding.id, {wedding, revision: cloudRevision})
        : await navigator.locks.request(prefix + wedding.id, saveLocal)
      if (connected) {sessionStorage.setItem("baraat.cloudWedding",wedding.id);setCloudRevision(next.revision); setSyncedWedding(wedding)}
      else setSaved(next)
      localStorage.setItem("baraat.active", wedding.id)
      dispatchEvent(new Event("wedding-selected"))
      history.replaceState({}, '', `/workspace?wedding=${wedding.id}`)
      setMessage(`Revision ${next.revision} saved ${connected ? 'to AWS' : 'on this browser'}.`)
    } catch (error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }

  async function loadCloud() {
    setBusy(true)
    try {
      const next = await cloudWorkspace(wedding.id)
      sessionStorage.setItem("baraat.cloudWedding",wedding.id); setWedding(next.wedding); setSyncedWedding(next.wedding); setCloudRevision(next.revision); selectStep(4)
      setMessage(`Cloud revision ${next.revision} loaded.`)
    } catch (error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    setBusy(true)
    try {
      await signIn(String(data.get('email')), String(data.get('password')))
      setConnected(true); setMessage('Signed in. Save a new cloud workspace or load the existing one.')
    } catch (error) { setMessage((error as Error).message) }
    finally { form.reset(); setBusy(false) }
  }

  async function share() {
    setBusy(true); setShareLink('')
    try {
      if (view !== 'Driver' && view !== 'Guest') return
      const url = await createRoleLink(wedding.id, view, actor)
      setShareLink(url)
      setMessage('This link grants read-only access for one hour.')
    } catch (error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }

  const cab = wedding.cabs.find(item => item.id === edit)
  const family = wedding.families.find(item => item.id === edit)
  const desk = wedding.desks.find(item => item.id === edit)
  const key = step === 1 ? 'cabs' : step === 2 ? 'families' : 'desks'
  const rows = wedding[key]
  const visible = pickups.filter(run => view === 'Coordinator' || (view === 'Driver' ? run.cab === actor : run.families.includes(actor)))
  const ready = Boolean(wedding.name && wedding.cabs.length && wedding.families.length)

  return <main className="app-main wedding-site builder">
    <p className="eyebrow">{connected ? 'Connected workspace' : 'Browser workspace'} · India Standard Time</p>
    <h1>{wedding.name || 'Create your wedding'}</h1>
    {!role && existing.length > 0 && <nav className="wedding-actions" aria-label="Saved browser weddings">
      {existing.map(item => <a className="wedding-button outline" key={item.wedding.id} href={`/workspace?wedding=${item.wedding.id}`}>{item.wedding.name}</a>)}
      <a className="wedding-button outline" href="/workspace">New wedding</a>
    </nav>}
    {!role && <nav className="builder-steps" aria-label="Setup steps">
      {steps.map((label, index) => <button key={label} type="button" className={index === step ? '' : 'secondary'}
        aria-current={index === step ? 'step' : undefined} disabled={index > 0 && !wedding.name} onClick={() => selectStep(index)}>{label}</button>)}
    </nav>}
    {!role && step < 4 && <section className="builder-panel">
      <h2>{steps[step]}</h2>
      {step > 0 && rows.length > 0 && <div className="entries-scroll"><table className="entries"><caption>{steps[step]} � {rows.length} saved entries</caption>
        <thead><tr>{(step === 1 ? ['Vehicle','Driver','Seats / bags','Available (IST)','Accessible'] : step === 2 ? ['Family','Service','Arrival (IST)','Gate','People / bags','Wait cap','Assistance'] : ['Coordinator','Post','Phone']).map(h => <th key={h}>{h}</th>)}<th>Actions</th></tr></thead>
        <tbody>{rows.map(item => <tr key={item.id}>{('driver' in item ? [item.name,item.driver,item.seats+' / '+item.bags,item.available.replace('T',' '),item.accessible?'Yes':'No'] :
          'people' in item ? [item.name,item.mode+' '+item.service,item.arrival.replace('T',' '),item.gate,item.people+' / '+item.bags,item.wait+' min',[item.priority?'Priority':'',item.accessible?'Wheelchair':''].filter(Boolean).join(', ') || 'Standard'] :
          [item.name,item.post,item.phone]).map((cell,i) => <td key={i}>{cell}</td>)}<td><button className="secondary" onClick={() => setEdit(item.id)}>Edit</button> <button className="secondary" onClick={() => {setWedding({...wedding,[key]:rows.filter(row => row.id !== item.id)});setEdit('')}}>Remove</button></td></tr>)}</tbody></table></div>}
      <form key={`${step}:${edit}`} onSubmit={submit} className="builder-form">
        {step === 0 && <>
          <Field label="Wedding name" name="name" value={wedding.name}/><Field label="City" name="city" value={wedding.city}/>
          <Field label="Venue or hotel address" name="hotel" value={wedding.hotel}/>
          <Field label="Railway station" name="station" value={wedding.station}/><Field label="Airport terminal" name="airport" value={wedding.airport}/>
          <Field label="Station to venue (minutes)" name="trainMinutes" type="number" min={1} max={360} value={wedding.trainMinutes}/>
          <Field label="Airport to venue (minutes)" name="flightMinutes" type="number" min={1} max={360} value={wedding.flightMinutes}/>
        </>}
        {step === 1 && <>
          <Field label="Cab name or plate" name="name" value={cab?.name}/><Field label="Driver name" name="driver" value={cab?.driver}/>
          <Field label="Passenger seats" name="seats" type="number" min={1} max={60} value={cab?.seats}/>
          <Field label="Bag slots" name="bags" type="number" min={0} max={120} value={cab?.bags}/>
          <Field label="Available from" name="available" type="datetime-local" value={cab?.available}/>
          <label className="check-field"><input type="checkbox" name="accessible" defaultChecked={cab?.accessible}/>Wheelchair accessible</label>
        </>}
        {step === 2 && <>
          <Field label="Family name" name="name" value={family?.name}/><Field label="People" name="people" type="number" min={1} max={60} value={family?.people}/>
          <Field label="Bags" name="bags" type="number" min={0} max={120} value={family?.bags}/>
          <Field label="Maximum wait (minutes)" name="wait" type="number" min={0} max={180} value={family?.wait ?? 30}/>
          <label>Arrival mode<select name="mode" defaultValue={family?.mode}><option>Train</option><option>Flight</option></select></label>
          <Field label="Train or flight number" name="service" value={family?.service}/>
          <Field label="Scheduled arrival" name="arrival" type="datetime-local" value={family?.arrival}/>
          <Field label="Pickup gate" name="gate" value={family?.gate}/>
          <label className="check-field"><input type="checkbox" name="priority" defaultChecked={family?.priority}/>Priority or elderly guests</label>
          <label className="check-field"><input type="checkbox" name="accessible" defaultChecked={family?.accessible}/>Wheelchair assistance needed</label>
        </>}
        {step === 3 && <>
          <Field label="Coordinator name" name="name" value={desk?.name}/>
          <label>Assigned post<select name="post" defaultValue={desk?.post}><option>Station Desk</option><option>Airport Desk</option><option>Hotel</option><option>Roaming</option></select></label>
          <Field label="Contact number" name="phone" type="tel" value={desk?.phone}/>
        </>}
        <div className="wedding-actions">
          <button disabled={step > 0 && !edit && rows.length >= 100}>{step === 0 ? 'Continue to fleet' : edit ? 'Save changes' : ['','Add cab','Add family','Add coordinator'][step]}</button>
          {step > 0 && <button type="button" className="secondary" onClick={() => selectStep(step + 1)}>{step === 3 ? 'Generate itinerary' : 'Continue'}</button>}
        </div>
      </form>
    </section>}
    {role && step < 4 && <p>Load this wedding through AWS workspace access below or select a saved wedding.</p>}
    {step === 4 && <section className="builder-panel">
      <div className="wedding-actions"><h2>{role ? ({Coordinator:"Pickup timeline",Driver:"Driver assignments",Guest:"Family pickup",Arrivals:"Train and flight arrivals"}[role]) : "Pickup itinerary"}</h2>{!role && <button disabled={!ready || busy} onClick={save}>{connected ? 'Save to AWS' : 'Save wedding'}</button>}</div>
      <p>Uses your drive times, 10 minutes for guests to reach the gate, and a return trip before each cab can pick up again.</p>
      {!ready && <p>Add wedding details, a cab and a family to generate a schedule.</p>}
      <div className="wedding-actions">
        {!role && <label>View as <select value={view} onChange={event => {setView(event.target.value); setActor(''); setShareLink('')}}>
          <option>Coordinator</option><option>Driver</option><option>Guest</option><option>Arrivals</option>
        </select></label>}
        {(view === 'Driver' || view === 'Guest') && <label>{view === 'Driver' ? 'Vehicle' : 'Family'} <select aria-label={view === 'Driver' ? 'Vehicle' : 'Family'} value={actor} onChange={event => {setActor(event.target.value); setShareLink('')}}>
          <option value="">Select…</option>{(view === 'Driver' ? wedding.cabs : wedding.families).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>}
      </div>
      {connected && cloudRevision > 0 && actor && <button className="secondary" onClick={share} disabled={busy}>Create scoped pickup link</button>}
      {shareLink && <div className="wedding-actions">
        <label>Pickup link <input readOnly value={shareLink} onFocus={event => event.target.select()}/></label>
        <button className="secondary" onClick={async () => {
          try { await navigator.clipboard.writeText(shareLink); setMessage('Pickup link copied.') }
          catch { setMessage('Select the pickup link to copy it manually.') }
        }}>Copy link</button>
      </div>}
      {view === 'Guest' && actor && <p>Warm Wait · Stay indoors until your driver confirms arrival. These times are planned.</p>}
      {view === 'Coordinator' && unassigned.length > 0 && <p className="unassigned"><strong>Needs review</strong> · {unassigned.map(item => item.name).join(', ')}. Check vehicle capacity, accessibility, availability or wait limits.</p>}
      {view === 'Arrivals' && <ul className="arrival-list">{[...new Map(wedding.families.map(item =>
        [JSON.stringify([item.mode, item.service, item.arrival]), item])).values()].map(item => <li key={item.id}>
          <strong>{item.mode} � {item.service}</strong> · {item.mode === 'Train' ? wedding.station : wedding.airport} · {pickupTime(new Date(item.arrival + '+05:30').getTime())} · Scheduled
          <p>{item.mode === 'Train' ? 'RailRadar' : 'Aviationstack'} {(connected || import.meta.env.DEV) && <button className="secondary" onClick={() => checkArrival(item)}>Check live status</button>}</p>
          <span role="status">{feedNote['baraat.feed:'+wedding.id+':'+item.id] || localStorage.getItem('baraat.feed:'+wedding.id+':'+item.id+':'+item.service+item.arrival+(item.mode === 'Train' ? wedding.station : wedding.airport))}</span>
        </li>)}</ul>}
      {view !== 'Arrivals' && <div className="workspace-runs">{visible.map(run => <article key={`${run.cab}:${run.at}`}>
        <h3>{wedding.cabs.find(item => item.id === run.cab)?.name}</h3>
        <p>{pickupTime(run.at)} · {run.mode === 'Train' ? wedding.station : wedding.airport}, {run.gate} → {wedding.hotel}</p>
        <p>Venue ETA {pickupTime(run.drop)}</p>
        <p>{wedding.families.filter(item => (view !== 'Guest' || item.id === actor) && run.families.includes(item.id)).map(item => item.name).join(', ')}</p>
        {!connected && (() => {
          const key = ['baraat.journey',wedding.id,run.cab,run.at,...run.families].join(':')
          const state = Number(localStorage.getItem(key) || 0)
          return <div><strong>{['Pickup scheduled','Driver on the way','Driver at the gate','Pickup complete'][state]}</strong>
            {view === 'Driver' && state < 3 && <button className="secondary" onClick={() => {
              localStorage.setItem(key,String(Math.max(state+1,Number(localStorage.getItem(key) || 0))))
              refreshJourneys(n => n + 1)
            }}>{['Leave for pickup','Confirm arrival at gate','Confirm pickup'][state]}</button>}
            {view === 'Guest' && state === 2 && <p>Meet your driver at {run.gate}.</p>}
          </div>
        })()}
      </article>)}</div>}
      {view === 'Coordinator' && wedding.desks.length > 0 && <ul className="arrival-list">{wedding.desks.map(item =>
        <li key={item.id}>{item.name} · {item.post} · {item.phone}</li>)}</ul>}
    </section>}
    {cloudEnabled && <details className="cloud-connect"><summary>AWS workspace access</summary>
      {connected ? <button onClick={loadCloud} disabled={busy}>Load latest cloud revision</button>
        : <form className="builder-form" onSubmit={authenticate}><Field label="Coordinator email" name="email" type="email"/>
          <Field label="Password" name="password" type="password"/><button disabled={busy}>Connect to AWS</button></form>}
    </details>}
    <p role="status">{message}</p>
  </main>
}
