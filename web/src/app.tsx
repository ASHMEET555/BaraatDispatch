import {useState} from 'react'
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
  if (path === '/pickup') return <SharedPickup />
  const transport = defaultMockPeopleClient

  // Driver and guest sessions mount directly, independently of the coordinator.
  const page = (() => {
    switch (path) {
      case '/': return <Landing />
      case '/workspace': return <WeddingWorkspace />
      case '/coordinator': return <>{guide && <aside className="app-main demo-guide">
        <div><strong>Explore Wedding 101</strong><ol><li>Apply the 45-minute fog delay.</li><li>See which family moves on the timeline.</li><li>Open <a href="/driver">Driver</a> and <a href="/guest">Guest Warm Wait</a> to see the pickup from each side.</li></ol></div>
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
          <a href="/workspace" aria-current={path === '/workspace' ? 'page' : undefined}>Your wedding</a>
          {routes.map(([href, label]) => <a key={href} href={href}
            aria-current={href === path ? 'page' : undefined}>{label}</a>)}
        </nav>
      </div>
    </header>
    {page}
  </>
}
