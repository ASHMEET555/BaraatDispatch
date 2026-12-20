import {buildItinerary,pickupTime} from './wedding-plan'
import type {Workspace} from './wedding-api'
import {useState} from 'react'

export function Landing() {
  const [workspace] = useState<Workspace | null>(() => {
    const id = localStorage.getItem('baraat.active')
    try {return JSON.parse(localStorage.getItem('baraat.wedding.'+id) || 'null')}
    catch {return null}
  })
  return <main className="wedding-site app-main">
    <section className="wedding-hero">
      <div className="hero-copy">
        <p className="eyebrow">Wedding transportation, made calmer</p>
        <h1>Every guest picked up.<br/><em>Even when plans change.</em></h1>
        <p>Plan pickups from the station and airport, give guests a place to wait indoors, and keep drivers on the assignments they’ve already started.</p>
        <div className="wedding-actions">
          <a className="wedding-button" href="/workspace">Create your wedding</a>
          {workspace ? <a className="wedding-button outline" href={'/coordinator?wedding='+workspace.wedding.id}>Open {workspace.wedding.name}</a> : <a className="wedding-button outline" href="/coordinator?guide=1">Explore Wedding 101</a>}
        </div>
      </div>
      {workspace ? <aside className="hero-board"><div className="hero-board-top"><span>{workspace.wedding.city}</span><span>Schedule v{workspace.revision}</span></div>
        <h2>{workspace.wedding.name}</h2>{buildItinerary(workspace.wedding).pickups.slice(0,3).map(run => <div className="example-row" key={run.cab+run.at}>
          <div><strong>{workspace.wedding.cabs.find(c => c.id === run.cab)?.name}</strong><small>{pickupTime(run.at)} � {run.gate}</small></div>
          <span>{run.families.length} {run.families.length === 1 ? 'family' : 'families'}</span></div>)}</aside> : <DelayPreview />}
    </section>
    <section className="wedding-features" aria-label="How it works">
      <article><span>Arrivals</span><h2>See what changed</h2><p>Keep train and flight arrivals in one place, with clearly labeled observations.</p></article>
      <article><span>Planning</span><h2>Keep pickups feasible</h2><p>Match families to available vehicles by seats, luggage, assistance needs and waiting limits.</p></article>
      <article><span>Warm Wait</span><h2>Give guests clear instructions</h2><p>Let guests wait indoors while coordinators and drivers work from the same schedule.</p></article>
    </section>
  </main>
}

function DelayPreview() {
  const [delayed, setDelayed] = useState(false)
  return <aside className="hero-board" aria-label="Interactive example pickup schedule">
    <div className="hero-board-top"><span>Wedding 101</span><span className="preview-tag">Guided demo</span></div>
    <h2>Morning arrivals</h2>
    <div className="example-row"><span className="example-dot"/><div><strong>Sharma family</strong><small>New Delhi Railway Station</small></div><span>Cab 01</span></div>
    <div className={`example-row ${delayed ? 'example-changed' : ''}`} aria-live="polite">
      <span className="example-dot clay"/><div><strong>Mehta family</strong><small>{delayed ? 'Train delayed by 45 min' : 'Train arriving on schedule'}</small></div><span>{delayed ? 'Cab 02' : 'Cab 01'}</span>
    </div>
    <button className="example-trigger" onClick={() => setDelayed(!delayed)}>{delayed ? 'Reset example' : 'Try a +45 min fog delay'} <span aria-hidden="true">→</span></button>
  </aside>
}
