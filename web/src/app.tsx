import { DriverPage, GuestPage, defaultMockPeopleClient } from './people'
import { ArrivalsPage } from './arrivals-page'
import { DemoBoard } from './demo-board'
import { PlannerPreview } from './shell'
import fixture from '../../contracts/v1/wedding-101.json'

const routes = [
  ['/', 'Coordinator'],
  ['/driver', 'Driver'],
  ['/guest', 'Guest'],
  ['/health', 'Arrivals'],
  ['/simulator', 'Planner replay'],
] as const

export function App() {
  const path = window.location.pathname.replace(/\/+$/, '') || '/'
  const transport = defaultMockPeopleClient

  // Driver and guest sessions mount directly, independently of the coordinator.
  const page = (() => {
    switch (path) {
      case '/': return <DemoBoard transport={transport} />
      case '/driver': return <DriverPage transport={transport} />
      case '/guest': return <GuestPage transport={transport} />
      case '/health': return <ArrivalsPage transport={transport} />
      case '/simulator': return <PlannerPreview board={fixture} />
      default: return <main className="app-main"><h1>Page not found</h1><a href="/">Back to coordinator</a></main>
    }
  })()

  return <>
    <header className="app-header">
      <div className="app-frame">
        <div className="app-brand">
          <a href="/">BaraatDispatch</a>
          <span className="demo-label">Local demo</span>
        </div>
        <nav aria-label="Demo views">
          {routes.map(([href, label]) => <a key={href} href={href}
            aria-current={href === path ? 'page' : undefined}>{label}</a>)}
        </nav>
      </div>
    </header>
    {page}
  </>
}
