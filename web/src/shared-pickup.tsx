import {useEffect, useState} from 'react'
import {cloudConfig} from './cloud'
import {pickupTime} from './wedding-plan'

type PickupView = {
  name: string; hotel: string; revision: number; role: string
  pickups: {cab: string; pickup: number; drop: number; hub: string; gate: string; families: string[]}[]
}

export function SharedPickup() {
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get('key') ?? '')
  const [snapshot, setSnapshot] = useState<PickupView>()
  const [message, setMessage] = useState('Loading pickup itinerary…')
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    if (!token || !cloudConfig.apiBaseUrl) {
      setMessage('This pickup link is unavailable.')
      return
    }
    fetch(`${cloudConfig.apiBaseUrl.replace(/\/$/, '')}/v1/workspace-links/exchange`, {
      method: 'POST', cache: 'no-store', referrerPolicy: 'no-referrer', signal: controller.signal,
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify({token}),
    }).then(async response => {
      if (!response.ok) throw Error('This pickup link has expired or is unavailable.')
      const result: PickupView = await response.json()
      setSnapshot(result); setMessage('')
    }).catch(error => {
      if (!controller.signal.aborted) {setSnapshot(undefined); setMessage(error.message)}
    })
    return () => controller.abort()
  }, [token, refresh])
  return <main className="app-main wedding-site builder">
    <h1>{snapshot?.name ?? 'Pickup itinerary'}</h1>
    <p role="status">{message}</p>
    {snapshot && <>
      <p>{snapshot.role === 'Guest' ? 'Warm Wait · Stay indoors until your driver confirms arrival.' : 'Driver itinerary'} · Schedule v{snapshot.revision}</p>
      <p>Destination {snapshot.hotel}</p>
      <div className="workspace-runs">{snapshot.pickups.map(run => <article key={`${run.cab}:${run.pickup}`}>
        <h2>{run.cab}</h2><p>{run.hub} · {run.gate}</p>
        <p>{pickupTime(run.pickup)} IST</p><p>{run.families.join(', ')}</p>
      </article>)}</div>
      {!snapshot.pickups.length && <p>No pickup has been assigned yet.</p>}
      <button className="secondary" onClick={() => setRefresh(refresh + 1)}>Refresh itinerary</button>
    </>}
  </main>
}
