import type {Workspace} from './wedding-api'
import {examples,showcaseId} from './workspace-directory'

export function Landing({active,saved}: {active:string;saved:Workspace[]}) {
  const link = (route:string,id=active)=>id ? route+'?wedding='+encodeURIComponent(id) : route
  return <main className="wedding-site app-main">
    <section className="wedding-hero">
      <div className="hero-copy">
        <p className="eyebrow">Wedding pickup operations</p>
        <h1>Every guest picked up.<br/><em>Even when plans change.</em></h1>
        <p>Track the journeys bringing guests to your wedding, turn arrivals into cab assignments, and share the pickup plan with each family.</p>
        <div className="wedding-actions">
          <a className="wedding-button" href={link('/map',showcaseId)}>Open road map</a>
          <a className="wedding-button outline" href="/workspace">Create your wedding</a>
        </div>
      </div>
      <aside className="hero-board">
        <div className="hero-board-top"><span>Operations pages</span></div>
        <h2>Station and airport to venue</h2>
        <a className="example-row feature-link" href={link('/map',showcaseId)}><strong>Road map</strong><small>OSRM routes and driving estimates →</small></a>
        <a className="example-row feature-link" href={link('/health')}><strong>Train and flight arrivals</strong><small>RailRadar and Aviationstack →</small></a>
        <a className="example-row feature-link" href={link('/coordinator')}><strong>Pickup board</strong><small>Vehicle assignments and waiting families →</small></a>
      </aside>
    </section>
    <section className="product-intro" aria-labelledby="saved-wedding-list">
      <h2 id="saved-wedding-list">Wedding workspaces</h2>
      <div className="wedding-actions">{saved.map(item=><a key={item.wedding.id} className="wedding-button outline" href={link('/coordinator',item.wedding.id)}>{item.wedding.name}</a>)}
        {examples.filter(example=>!saved.some(item=>item.wedding.id===example.id)).map(example=><a key={example.id} className="wedding-button outline" href={link('/coordinator',example.id)}>{example.name}</a>)}
      </div>
    </section>
    <section className="wedding-features" aria-label="Operations pages">
      <article><span>Arrivals</span><h2>One check per journey</h2><p>Group families on the same service and review delays before updating the plan.</p><a href={link('/health')}>Open arrivals</a></article>
      <article><span>Driver</span><h2>Know the next pickup</h2><p>See the departure time, passenger roster and meeting point for each vehicle.</p><a href={link('/driver')}>Open driver assignments</a></article>
      <article><span>Guest</span><h2>Find your cab</h2><p>Find your family's pickup details and where to wait.</p><a href={link('/guest')}>Open family pickup</a></article>
    </section>
  </main>
}
