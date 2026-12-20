import {Landing} from './landing'
import {SharedPickup} from './shared-pickup'
import {WeddingWorkspace} from './wedding-workspace'
import {DriverPage, GuestPage, defaultMockPeopleClient} from './people'
import {DemoBoard} from './demo-board'
import {ArrivalsPage} from './arrivals-page'
import {PlannerPreview} from './shell'
import {openShowcase, savedWeddings, savedWorkspace, showcaseId} from './workspace-directory'
import fixture from '../../contracts/v1/wedding-101.json'

const roles = {'/coordinator':'Coordinator','/driver':'Driver','/guest':'Guest','/health':'Arrivals','/map':'Map'} as const
const routes = [...Object.entries(roles), ['/simulator','Planning Lab']]

export function App() {
  const path = location.pathname.replace(/\/+$/, '') || '/'
  const params = new URLSearchParams(location.search)
  const id = params.get('wedding')
  const rehearsal = import.meta.env.DEV && params.has('rehearsal')
  if (path === '/pickup') return <SharedPickup />
  const saved = savedWeddings()
  const remembered = localStorage.getItem('baraat.activeWedding')
  // Keep a stable URL for each wedding, including when multiple profiles are saved.
  const active = id || (remembered && savedWorkspace(remembered) ? remembered : saved[0]?.wedding.id) || showcaseId
  const role = roles[path as keyof typeof roles]
  const workspace = path === '/workspace' || Boolean(role)
  const selected = path === '/workspace' ? id ?? '' : active
  if (workspace && selected === showcaseId) openShowcase()
  const link = (url: string, weddingId=active) => url+'?wedding='+encodeURIComponent(weddingId)
  return <>
    <header className="app-header"><div className="app-frame product-nav">
      <div className="app-brand"><a href="/">BaraatDispatch</a>
        <a className="wedding-button outline" href={link('/workspace')}>Open wedding</a>
      </div>
      <nav aria-label="Main navigation">
        <a href={link('/workspace')} aria-current={path === '/workspace' ? 'page' : undefined}>Your wedding</a>
        {routes.map(([url,label])=><a key={url} href={link(url)} aria-current={url===path?'page':undefined}>{label}</a>)}
      </nav>
    </div></header>
    {rehearsal && role && role !== 'Map' ? ({
      Coordinator:<DemoBoard transport={defaultMockPeopleClient}/>,
      Driver:<DriverPage transport={defaultMockPeopleClient}/>,
      Guest:<GuestPage transport={defaultMockPeopleClient}/>,
      Arrivals:<ArrivalsPage transport={defaultMockPeopleClient}/>,
    }[role]) : path === '/' ? <Landing active={active} saved={saved}/>
      : workspace ? <WeddingWorkspace key={selected+path} workspaceId={selected} initialView={role} pinned={Boolean(role)}/>
      : path === '/simulator' ? <><aside className="app-main product-intro"><h2>Compare pickup plans</h2><p>Choose a disruption to see which families move, which cab commitments stay fixed, and which pickups need attention. This planning exercise uses Wedding 101.</p></aside><PlannerPreview board={fixture}/></>
      : <main className="app-main"><h1>Page not found</h1><a href="/">Back to home</a></main>}
  </>
}
