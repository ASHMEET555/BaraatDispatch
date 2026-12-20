import {useState,type FormEvent} from 'react'
import {pickupTime} from './wedding-plan'

export function ServiceLookup() {
  const [result,setResult] = useState('')
  const [busy,setBusy] = useState(false)
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data=new FormData(event.currentTarget)
    const query=new URLSearchParams({mode:String(data.get('mode')),service:String(data.get('service')).replace(/[\s-]+/g,'').toUpperCase(),date:String(data.get('date')),hub:String(data.get('hub')).trim().toUpperCase()})
    setBusy(true)
    try {
      const response=await fetch('/__workspace_arrival?'+query,{method:'POST'})
      const payload=await response.json()
      const observation=payload.observation
      setResult(observation ? [payload.source,observation.status.replaceAll('_',' '),pickupTime(Date.parse(observation.checked))+' IST',payload.message].filter(Boolean).join(' · ') : payload.message || 'No observation available.')
    } catch {setResult('Arrival lookup is unavailable.')}
    finally {setBusy(false)}
  }
  return <section className="builder-panel"><h2>Check a train or flight</h2>
    <p>Enter the operating date and arrival station or airport code. Repeated checks use the same server cache for 15 minutes.</p>
    {import.meta.env.DEV ? <form className="builder-form" onSubmit={submit}>
      <label>Mode<select name="mode"><option>Train</option><option>Flight</option></select></label>
      <label>Service number<input name="service" required maxLength={12}/></label>
      <label>Operating date<input type="date" name="date" required/></label>
      <label>Destination code<input name="hub" required maxLength={5} pattern="[A-Za-z]{2,5}" placeholder="NDLS or DEL"/></label>
      <button disabled={busy}>{busy?'Checking…':'Check live status'}</button>
    </form> : <p>Open an AWS-connected wedding to check its saved journeys.</p>}
    <p role="status">{result}</p>
  </section>
}
