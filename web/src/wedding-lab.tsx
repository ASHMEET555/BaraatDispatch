import {useState} from 'react'
import {buildItinerary, indianTime, journeyKey, pickupTime, type Wedding} from './wedding-plan'

export function WeddingLab({wedding}: {wedding:Wedding}) {
  const journeys = [...new Map(wedding.families.map(f=>[journeyKey(wedding,f),f])).entries()]
  const [service,setService] = useState(journeys[0]?.[0] ?? '')
  const [scenario,setScenario] = useState('Delay')
  const [minutes,setMinutes] = useState(45)
  const [result,setResult] = useState<ReturnType<typeof buildItinerary>>()
  const base = buildItinerary(wedding)
  const family = journeys.find(([id])=>id===service)?.[1]
  function run() {
    if (!family) return
    const kind = scenario === 'Delay' ? 'Delay' : 'Cancellation'
    const eta = kind === 'Delay' ? (wedding.disruptions?.[service]?.eta ?? indianTime(family.arrival))+minutes*60000 : null
    setResult(buildItinerary({...wedding,disruptions:{...wedding.disruptions,[service]:{kind,eta,gate:wedding.disruptions?.[service]?.gate ?? '',reason:'Planning Lab',at:Date.now()}}}))
  }
  const nextByFamily = new Map(result?.pickups.flatMap(p=>p.families.map(id=>[id,p] as const)))
  const beforeByFamily = new Map(base.pickups.flatMap(p=>p.families.map(id=>[id,p] as const)))
  const changed = wedding.families.filter(f=>{
    const before=beforeByFamily.get(f.id), after=nextByFamily.get(f.id)
    return before?.cab!==after?.cab || before?.at!==after?.at
  })
  const describe=(p:ReturnType<typeof buildItinerary>['pickups'][number] | undefined)=>p ? (wedding.cabs.find(c=>c.id===p.cab)?.name ?? 'Cab')+' · '+pickupTime(p.at) : 'Needs review'
  return <main className="app-main wedding-site builder">
    <p className="eyebrow">{wedding.name}</p><h1>Planning Lab</h1>
    <section className="builder-panel">
      <h2>Test a change before applying it</h2>
      <p>The planner groups families when a cab has enough seats and luggage space. It also checks accessibility, maximum wait and whether a cab can return in time. This comparison leaves your saved schedule intact.</p>
      <div className="builder-form">
        <label>Scenario<select value={scenario} onChange={e=>{setScenario(e.target.value);setResult(undefined)}}><option>Delay</option><option>Cancellation</option></select></label>
        <label>Journey<select value={service} onChange={e=>{setService(e.target.value);setResult(undefined)}}>{journeys.map(([key,f])=><option key={key} value={key}>{f.mode} {f.service} · {f.serviceDate || f.arrival.slice(0,10)}</option>)}</select></label>
        {scenario==='Delay' && <label>Delay in minutes<input type="number" min={1} max={360} value={minutes} onChange={e=>{setMinutes(e.target.valueAsNumber);setResult(undefined)}}/></label>}
      </div>
      <p>{scenario==='Delay' ? 'The selected service arrives later. The planner tries to fit its families into feasible pickups.' : 'The selected service is cancelled. Its pickups are suspended for coordinator review.'}</p>
      <button disabled={!family || (scenario==='Delay' && !(minutes>=1 && minutes<=360))} onClick={run}>Run scenario</button>
      {result && <section className="lab-result" aria-live="polite"><h2>Before and after</h2>
        <p>{base.pickups.length} to {result.pickups.length} pickups · {changed.length} families affected · {result.unassigned.length} families need review</p>
        {changed.length>0 && <div className="entries-scroll"><table className="entries"><thead><tr><th>Family</th><th>Before</th><th>After</th></tr></thead>
        <tbody>{changed.map(f=><tr key={f.id}><td>{f.name}</td><td>{describe(beforeByFamily.get(f.id))}</td><td>{describe(nextByFamily.get(f.id))}</td></tr>)}</tbody></table></div>}
      </section>}
    </section>
  </main>
}
