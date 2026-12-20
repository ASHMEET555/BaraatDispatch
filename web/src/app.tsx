import {Landing} from './landing'
import {SharedPickup} from './shared-pickup'
import {WeddingWorkspace} from './wedding-workspace'
import {DriverPage, GuestPage, defaultMockPeopleClient} from './people'
import {DemoBoard} from './demo-board'
import {ArrivalsPage} from './arrivals-page'
import {PlannerPreview} from './shell'
import {examples, openExample, savedWeddings, savedWorkspace, showcaseId} from './workspace-directory'
import {WeddingLab} from './wedding-lab'
import {ServiceLookup} from './service-lookup'
import fixture from '../../contracts/v1/wedding-101.json'

const roles = {'/coordinator':'Coordinator','/driver':'Driver','/guest':'Guest','/health':'Arrivals','/map':'Map'} as const
const routes = [...Object.entries(roles), ['/simulator','Planning Lab']]

const overviews: Record<string,[string,string]> = {
  '/coordinator':['Coordinator','Manage the pickup schedule, review cab assignments and find families who still need a ride.'],
  '/driver':['Driver','View a vehicle’s departures, meeting points and passenger roster for the selected wedding.'],
  '/guest':['Guest','Find your family’s planned pickup, vehicle and meeting point. For a private view, use the pickup link sent by your coordinator.'],
  '/health':['Arrivals','Check services on demand, or open a wedding to group its families by journey and review schedule changes.'],
  '/map':['Road map','Choose a wedding to see its real road routes between the pickup hubs and venue.'],
  '/simulator':['Planning Lab','Choose a wedding and test a disruption against its schedule. Compare pickup assignments before and after the change.'],
}

export function App() {
  const path = location.pathname.replace(/\/+$/, '') || '/'
  const params = new URLSearchParams(location.search)
  const id = params.get('wedding')
  const rehearsal = params.has('rehearsal')
  if (path === '/pickup') return <SharedPickup />
  if (id) openExample(id)
  const saved = savedWeddings()
  const role = roles[path as keyof typeof roles]
  const selected = id ? savedWorkspace(id) : null
  const choices = [...saved.map(item=>item.wedding), ...examples.filter(example=>!saved.some(item=>item.wedding.id===example.id))]
  const link = (url: string, weddingId=id) => weddingId ? url+'?wedding='+encodeURIComponent(weddingId) : url
  const overview = overviews[path]
  const original = role && role !== 'Map' ? ({
    Coordinator:<DemoBoard transport={defaultMockPeopleClient}/>,
    Driver:<DriverPage transport={defaultMockPeopleClient}/>,
    Guest:<GuestPage transport={defaultMockPeopleClient}/>,
    Arrivals:<ArrivalsPage transport={defaultMockPeopleClient}/>,
  }[role]) : path === '/simulator' ? <PlannerPreview board={fixture}/> : null
  return <>
    <header className="app-header"><div className="app-frame product-nav">
      <div className="app-brand"><a href="/">BaraatDispatch</a>
        <a className="wedding-button outline" href={link('/workspace')}>Open wedding</a>
      </div>
      <nav aria-label="Main navigation">
        <a href={link('/workspace')} aria-current={path === '/workspace' ? 'page' : undefined}>Your wedding</a>
        {routes.map(([url,label])=><a key={url} href={link(url)} aria-current={url===path?'page':undefined}>{label}</a>)}
      </nav>
      {id && <div className="wedding-actions" aria-label="Selected wedding"><strong>{selected?.wedding.name ?? 'Wedding workspace'}</strong><a href={overview ? path : '/'}>Switch wedding</a></div>}
    </div></header>
    {rehearsal && role && role !== 'Map' ? ({
      Coordinator:<DemoBoard transport={defaultMockPeopleClient}/>,
      Driver:<DriverPage transport={defaultMockPeopleClient}/>,
      Guest:<GuestPage transport={defaultMockPeopleClient}/>,
      Arrivals:<ArrivalsPage transport={defaultMockPeopleClient}/>,
    }[role]) : rehearsal && path === '/simulator' ? <PlannerPreview board={fixture}/>
      : path === '/' ? <Landing active={id ?? ''} saved={saved}/>
      : path === '/workspace' || (role && id)
        ? <WeddingWorkspace key={(id ?? '')+path} workspaceId={id ?? ''} initialView={role} pinned={Boolean(role)}/>
      : path === '/simulator' && selected ? <WeddingLab key={selected.wedding.id} wedding={selected.wedding}/>
      : overview ? <div className="app-main wedding-site builder overview">
        <p className="eyebrow">Wedding pickup operations</p><h1>{overview[0]}</h1><p>{overview[1]}</p>
        <section className="builder-panel"><h2>Choose a wedding</h2><div className="wedding-features">
          {choices.map(wedding=><article key={wedding.id}><span>{wedding.city}</span><h2>{wedding.name}</h2>
            <p>{wedding.cabs.length} vehicles · {wedding.families.reduce((count,f)=>count+f.people,0)} guests</p>
            <a className="wedding-button outline" href={link(path,wedding.id)}>Open {wedding.name}</a></article>)}
        </div><div className="wedding-actions"><a href="/workspace">Create a wedding</a>
          <a href={path+'?rehearsal=1'} hidden={path==='/map'}>Open Wedding 101 exercise</a></div></section>
        {path==='/health' && <ServiceLookup/>}
        {original && <section className="original-workflow" aria-label="Wedding 101 practice workspace">
          <h2>Wedding 101 practice workspace</h2><p>Try the original controls below. Changes stay in this practice workspace.</p>
          {original}
        </section>}
      </div>
      : <main className="app-main"><h1>Page not found</h1><a href="/">Back to home</a></main>}
  </>
}
