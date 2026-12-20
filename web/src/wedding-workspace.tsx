import {WorkspaceArrivals} from './workspace-arrivals'
import {lazy, Suspense, useEffect, useState, type FormEvent} from 'react'
import {cloudEnabled, cloudWorkspace, createRoleLink, signIn, type Workspace} from './wedding-api'
import {buildItinerary, hubName, journeyKey, newWedding, pickupTime, type Wedding} from './wedding-plan'

const WorkspaceMap = lazy(() => import('./workspace-map').then(module => ({default:module.WorkspaceMap})))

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

const pageIntro: Record<string,[string,string]> = {
  Coordinator:['Pickup operations','Review cab assignments, pickup times and families who still need a ride.'],
  Driver:['Driver assignments','Choose a vehicle to see its pickup times, meeting points and passenger roster.'],
  Guest:['Family pickup','Choose a family to see their cab and meeting point. Wait indoors until your pickup is confirmed.'],
  Arrivals:['Train and flight arrivals','Review journeys by service and destination. Check RailRadar or Aviationstack on demand, then review any timing change before applying it. Repeat checks reuse the server result for 15 minutes.'],
  Map:['Pickup road map','See the actual roads between the pickup hub and venue, with driving distance and estimated duration.'],
}
export function WeddingWorkspace({workspaceId = storageId, initialView = 'Coordinator', pinned = false}: {workspaceId?:string;initialView?:string;pinned?:boolean} = {}) {
  const [saved, setSaved] = useState<Workspace | null>(() => readSaved(workspaceId))
  const [wedding, setWedding] = useState(() => saved?.wedding ?? {...newWedding(), ...(workspaceId ? {id: workspaceId} : {})})
  useEffect(() => {
    if (workspaceId && saved) localStorage.setItem('baraat.activeWedding',workspaceId)
  }, [workspaceId,saved])
  const [step, setStep] = useState(saved ? 4 : 0)
  const [edit, setEdit] = useState('')
  const [message, setMessage] = useState('')
  const [connected, setConnected] = useState(false)
  const [cloudRevision, setCloudRevision] = useState(0)
  const [syncedWedding, setSyncedWedding] = useState<Wedding>()
  const [busy, setBusy] = useState(false)
  const [view, setView] = useState(initialView)
  const [actor, setActor] = useState(initialView === 'Driver' ? wedding.cabs[0]?.id ?? '' : initialView === 'Guest' ? wedding.families[0]?.id ?? '' : '')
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
    if (Array.from(form.entries()).some(([key,value]) => !['serviceDate','hub'].includes(key) && typeof value === 'string' && !value.trim())) {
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
      arrival: string('arrival'), ...(string('hub') && string('mode') === 'Train' ? {hub:string('hub')} : {}), ...(string('serviceDate') ? {serviceDate:string('serviceDate')} : {}), gate: string('gate')})})
    if (step === 3) setWedding({...wedding, desks: replace(wedding.desks, {id: rowId, name: string('name'), post: string('post'), phone: string('phone')})})
    event.currentTarget.reset()
    setEdit('')
    setMessage('')
  }

  async function persist(draft: Wedding) {
    const keys = new Set(draft.families.map(family => journeyKey(draft,family)))
    const candidate = draft.disruptions ? {...draft,disruptions:Object.fromEntries(Object.entries(draft.disruptions).filter(([key])=>keys.has(key)))} : draft
    const next = connected ? await cloudWorkspace(candidate.id,{wedding:candidate,revision:cloudRevision})
      : await navigator.locks.request(prefix + candidate.id, () => {
        const latest = readSaved(candidate.id)
        if (latest && latest.revision !== saved?.revision) throw Error('This wedding changed in another tab. Reload before saving.')
        const result = {wedding:candidate,revision:(latest?.revision ?? 0)+1}
        localStorage.setItem(prefix+candidate.id,JSON.stringify(result))
        return result
      })
    if (connected) {setCloudRevision(next.revision);setSyncedWedding(next.wedding)}
    else setSaved(next)
    setWedding(next.wedding)
    localStorage.setItem('baraat.activeWedding',candidate.id)
    history.replaceState({}, '', location.pathname+'?wedding='+candidate.id)
    return next
  }

  async function save() {
    setBusy(true)
    try {
      const next = await persist(wedding)
      setMessage('Revision '+next.revision+' saved '+(connected?'to AWS':'on this browser')+'.')
    } catch (error) {setMessage((error as Error).message)}
    finally {setBusy(false)}
  }

  async function updateOperations(next: Wedding) {
    if (!ready) throw Error('Add wedding details, fleet and families first.')
    if (connected && !cloudRevision) throw Error('Save or load this wedding first.')
    await persist(next)
  }

  async function loadCloud() {
    setBusy(true)
    try {
      const next = await cloudWorkspace(wedding.id)
      setWedding(next.wedding); setSyncedWedding(next.wedding); setCloudRevision(next.revision); selectStep(4)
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
    {pinned && <div className="product-intro"><h2>{pageIntro[view][0]}</h2><p>{pageIntro[view][1]}</p>
      <a href={'/workspace?wedding='+encodeURIComponent(wedding.id)}>Edit wedding and schedule</a></div>}
    {!pinned && (saved || cloudRevision > 0) && <nav className="wedding-actions" aria-label="Wedding operations">
      {Object.entries({Coordinator:'/coordinator',Driver:'/driver',Guest:'/guest',Arrivals:'/health',Map:'/map','Planning Lab':'/simulator'}).map(([label,path])=>
        <a className="wedding-button outline" key={path} href={path+'?wedding='+encodeURIComponent(wedding.id)}>{label}</a>)}
    </nav>}
    {!pinned && existing.length > 0 && <nav className="wedding-actions" aria-label="Saved browser weddings">
      {existing.map(item => <a className="wedding-button outline" key={item.wedding.id} href={`/workspace?wedding=${item.wedding.id}`}>{item.wedding.name}</a>)}
      <a className="wedding-button outline" href="/workspace">New wedding</a>
    </nav>}
    {!pinned && <nav className="builder-steps" aria-label="Setup steps">
      {steps.map((label, index) => <button key={label} type="button" className={index === step ? '' : 'secondary'}
        aria-current={index === step ? 'step' : undefined} disabled={index > 0 && !wedding.name} onClick={() => selectStep(index)}>{label}</button>)}
    </nav>}
    {step < 4 && <section className="builder-panel">
      <h2>{steps[step]}</h2>
      {step > 0 && rows.length > 0 && <div className="entries-scroll"><table className="entries"><caption>{steps[step]} · {rows.length} saved entries</caption>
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
          {Object.keys(wedding.hubs ?? {}).length > 0 && <label>Rail pickup hub<select name="hub" defaultValue={family?.hub === 'Flight' ? '' : family?.hub}><option value="">Primary hub</option>{Object.entries(wedding.hubs ?? {}).map(([id,hub])=><option key={id} value={id}>{hub.name}</option>)}</select></label>}
          <Field label="Train or flight number" name="service" value={family?.service}/>
          <label>Operating date (optional)<input name="serviceDate" type="date" defaultValue={family?.serviceDate}/></label>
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
    {step === 4 && <section className="builder-panel">
      <div className="wedding-actions"><h2>{pinned ? (view === "Map" ? "Road routes" : view === "Arrivals" ? "Arrival groups" : "Pickup itinerary") : "Pickup itinerary"}</h2>{!pinned && <button disabled={!ready || busy} onClick={save}>{connected ? 'Save to AWS' : 'Save wedding'}</button>}</div>
      <p>Uses your drive times, 10 minutes for guests to reach the gate, and a return trip before each cab can pick up again.</p>
      {!ready && <p>Add wedding details, a cab and a family to generate a schedule.</p>}
      <div className="wedding-actions">
        {!pinned && <label>View as <select value={view} onChange={event => {setView(event.target.value); setActor(''); setShareLink('')}}>
          <option>Coordinator</option><option>Driver</option><option>Guest</option><option>Arrivals</option><option>Map</option>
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
      {view === 'Arrivals' && <WorkspaceArrivals wedding={wedding} connected={connected && cloudRevision > 0} update={updateOperations}/>}
      {view === 'Map' && <Suspense fallback={<p>Loading map…</p>}><WorkspaceMap initialRoad={pinned} wedding={wedding} connected={connected && cloudRevision > 0} update={updateOperations}/></Suspense>}
      {view === 'Guest' && actor && !visible.length && <p>Your pickup is awaiting coordinator review.</p>}
      {view !== 'Arrivals' && view !== 'Map'  && <div className="workspace-runs">{visible.map(run => <article key={`${run.cab}:${run.at}`}>
        <h3>{wedding.cabs.find(item => item.id === run.cab)?.name}</h3>
        <p>{pickupTime(run.at)} · {hubName(wedding,run.hub)}, {run.gate} → {wedding.hotel}</p>
        <p>Venue ETA {pickupTime(run.drop)}</p>
        <p>{wedding.families.filter(item => (view !== 'Guest' || item.id === actor) && run.families.includes(item.id)).map(item => item.name).join(', ')}</p>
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
