import {useEffect, useState} from 'react'
import {Landing} from './landing'
import {SharedPickup} from './shared-pickup'
import {WeddingWorkspace} from './wedding-workspace'
import { DriverPage, GuestPage, defaultMockPeopleClient } from './people'
import { ArrivalsPage } from './arrivals-page'
import { DemoBoard } from './demo-board'
import { PlannerPreview } from './shell'
import fixture from '../../contracts/v1/wedding-101.json'

const routes = [
  ['/coordinator', 'Coordinator'],
  ['/driver', 'Driver'],
  ['/guest', 'Guest'],
  ['/health', 'Arrivals'],
  ['/simulator', 'Planner replay'],
] as const

export function App() {
  const path = window.location.pathname.replace(/\/+$/, '') || '/'
  const [guide, setGuide] = useState(path === '/coordinator' && new URLSearchParams(location.search).has('guide'))
  const params = new URLSearchParams(location.search)
  const sample = params.has('guide') || params.has('example') || params.has('token')
  const activeId = () => params.get('wedding') || localStorage.getItem('baraat.active') ||
    Object.keys(localStorage).find(key => key.startsWith('baraat.wedding.'))?.slice('baraat.wedding.'.length)
  const [active, setActive] = useState(activeId)
  useEffect(() => {
    const update = () => setActive(localStorage.getItem('baraat.active') ?? undefined)
    window.addEventListener('wedding-selected', update)
    return () => window.removeEventListener('wedding-selected', update)
  }, [])
  const destination = (href: string) => sample ? href + '?example=1' : active ? href + '?wedding=' + encodeURIComponent(active) : href
  const role = routes.find(([href]) => href === path)?.[1]
  if (path === '/pickup') return <SharedPickup />
  const transport = defaultMockPeopleClient

  // Driver and guest sessions mount directly, independently of the coordinator.
  const page = (() => {
    if (role && !sample) return active
      ? <WeddingWorkspace workspaceId={active} role={role === 'Planner replay' ? 'Coordinator' : role}/>
      : <main className="app-main builder"><h1>Select your wedding</h1><p>Save a wedding to open your pickup schedule.</p><a className="wedding-button" href="/workspace">Create your wedding</a></main>
    switch (path) {
      case '/': return <Landing />
      case '/workspace': return <WeddingWorkspace />
      case '/coordinator': return <>{guide && <aside className="app-main demo-guide">
        <div><strong>Explore Wedding 101</strong><ol><li>Apply the 45-minute fog delay.</li><li>See which family moves on the timeline.</li><li>Open <a href="/driver?example=1">Driver</a> and <a href="/guest?example=1">Guest Warm Wait</a> to see the pickup from each side.</li></ol></div>
        <button className="secondary" onClick={() => setGuide(false)}>Dismiss guide</button>
      </aside>}<DemoBoard transport={transport} /></>
      case '/driver': return <DriverPage transport={transport} />
      case '/guest': return <GuestPage transport={transport} />
      case '/health': return <ArrivalsPage transport={transport} />
      case '/simulator': return <PlannerPreview board={fixture} />
      default: return <main className="app-main"><h1>Page not found</h1><a href="/">Back to home</a></main>
    }
  })()

  return <>
    <header className="app-header">
      <div className="app-frame">
        <div className="app-brand">
          <a href="/">BaraatDispatch</a>

        </div>
        <nav aria-label="Main navigation">
          <a href={active ? "/workspace?wedding=" + active : "/workspace"} aria-current={path === '/workspace' ? 'page' : undefined}>Your wedding</a>
          {routes.filter(([href]) => sample || href !== "/simulator").map(([href, label]) => <a key={href} href={destination(href)}
            aria-current={href === path ? 'page' : undefined}>{label}</a>)}
        </nav>
      </div>
    </header>
    {page}
  </>
}
