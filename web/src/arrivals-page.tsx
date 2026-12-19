import { useEffect, useState } from 'react'
import { ArrivalHealth, type PeopleTransport } from './people'

type Observation = Record<'serviceNumber' | 'serviceDate' | 'destination' | 'status'
  | 'scheduledAt' | 'estimatedAt' | 'actualAt' | 'observedAt', string | null>
type Snapshot = {
  capturedAt: string
  feeds: {
    provider: 'railradar' | 'aviationstack'
    mode: 'TRAIN' | 'FLIGHT'
    outcome: 'LIVE_SUCCESS' | 'LIVE_FAULT' | 'SKIPPED_MISSING_ENV'
    observation: Observation | null
    fault: {kind: string | null; statusCode: number | null} | null
  }[]
}

const ist = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short',
})

function formatTime(value: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return 'Unavailable'
  return `${ist.format(new Date(value))} IST`
}

export function ArrivalsPage({transport}: {transport: PeopleTransport}) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [message, setMessage] = useState('Reading the saved provider results…')

  useEffect(() => {
    if (!import.meta.env.DEV) {
      setMessage('Saved provider results are available on the local development server.')
      return
    }
    const controller = new AbortController()
    // This endpoint only reads disk. Page visits spend no provider requests.
    fetch('/__arrival_snapshot', {signal: controller.signal, cache: 'no-store'})
      .then(async response => {
        if (response.status === 404) {
          setMessage('No provider capture yet. Run the local capture command to load one observation from each feed.')
          return
        }
        if (!response.ok) throw new Error('Snapshot unavailable')
        setSnapshot(await response.json() as Snapshot)
        setMessage('')
      })
      .catch(() => {
        if (!controller.signal.aborted) setMessage('Could not read the saved provider results.')
      })
    return () => controller.abort()
  }, [])

  return <main className="app-main">
    <h1>Arrival feeds</h1>
    <section className="feed-section" aria-labelledby="provider-feeds">
      <h2 id="provider-feeds">Live provider snapshots</h2>
      <p>Saved observations. Opening or refreshing this page uses no provider quota.</p>
      <p role="status">{message || (snapshot && `Captured ${formatTime(snapshot.capturedAt)}`)}</p>
      {snapshot && <div className="run-board">
        {snapshot.feeds.map(feed => {
          const observation = feed.observation
          const name = feed.provider === 'railradar' ? 'RailRadar' : 'Aviationstack'
          return <article className="run-card" key={feed.provider} aria-label={name}>
            <header>
              <h3>{name} · {feed.mode === 'TRAIN' ? 'Train' : 'Flight'}</h3>
              <span className={observation ? 'run-state success' : 'run-state'}>
                {observation ? 'Live capture' : feed.outcome === 'SKIPPED_MISSING_ENV' ? 'Key missing' : 'Capture failed'}
              </span>
            </header>
            {observation
              ? <><p><strong>{observation.serviceNumber ?? 'Unknown service'}</strong> · {observation.destination ?? 'Unknown destination'}</p>
                <p>Status: {observation.status?.toLowerCase().replaceAll('_', ' ') ?? 'Unavailable'}</p>
                <dl className="arrival-times">
                  <dt>Scheduled</dt><dd>{formatTime(observation.scheduledAt)}</dd>
                  <dt>Estimated</dt><dd>{formatTime(observation.estimatedAt)}</dd>
                  <dt>Actual</dt><dd>{formatTime(observation.actualAt)}</dd>
                  {observation.observedAt && <><dt>Observed</dt><dd>{formatTime(observation.observedAt)}</dd></>}
                </dl></>
              : feed.fault && <p>{feed.fault.kind?.toLowerCase().replaceAll('_', ' ') ?? 'Unknown error'}
                {feed.fault.statusCode && ` (HTTP ${feed.fault.statusCode})`}</p>}
          </article>
        })}
      </div>}
    </section>
    <section className="feed-section" aria-labelledby="sample-feeds">
      <h2 id="sample-feeds">Wedding 101 simulated feeds</h2>
      <ArrivalHealth transport={transport} />
    </section>
  </main>
}
