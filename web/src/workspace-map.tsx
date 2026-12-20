import {useEffect, useRef, useState, type FormEvent} from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import defaultRoads from './default-roads.json'
import {workspaceAction} from './wedding-api'
import {buildItinerary, hubName, pickupTime, type Hub, type Point, type Wedding} from './wedding-plan'

type Road = {line: Point[]; meters: number; seconds: number}

const degrees = ([lat,lon]: Point): L.LatLngTuple => [lat / 1e6,lon / 1e6]
const distance = (a: Point,b: Point) => L.latLng(degrees(a)).distanceTo(degrees(b))

// Move by cumulative road distance so dense vertices do not slow the marker.
export function alongRoad(line: Point[], fraction: number): L.LatLngTuple {
  const lengths = line.slice(1).map((p,i)=>distance(line[i],p))
  let remaining = Math.min(1,Math.max(0,fraction))*lengths.reduce((a,b)=>a+b,0)
  for (let i=0;i<lengths.length;i++) {
    const span = lengths[i]
    if (span > 0 && remaining <= span) {
      const a = line[i], b = line[i+1], f = remaining/span
      return degrees([a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f])
    }
    remaining -= span
  }
  return degrees(line[line.length-1])
}

let localNext = 0
async function roadFor(wedding: Wedding, from: Hub, to: Hub, connected: boolean): Promise<Road> {
  const a = wedding.points?.[from], b = wedding.points?.[to]
  if (!a || !b) throw Error('Save the route endpoints first.')
  if (a[0] === b[0] && a[1] === b[1]) throw Error('Route endpoints must differ.')
  const corridor = [a,b].map(([lat,lon])=>`${lon/1e6},${lat/1e6}`).join(';')
  const key = 'baraat.road:' + corridor
  try {
    const stored = JSON.parse(localStorage.getItem(key) ?? 'null')
    if (stored && Date.now()-stored.at < 7*86400000) return stored.road
  } catch { /* A stale browser entry should not block a new request. */ }
  const bundled = (defaultRoads as Record<string,{line:number[][];meters:number;seconds:number}>)[corridor]
  if (bundled) return {...bundled,line:bundled.line.map(([lat,lon])=>[lat,lon])}
  let road: Road
  if (connected) road = await workspaceAction<Road>(wedding.id,'road',{from,to})
  else {
    if (Date.now() < localNext) throw Error('Wait a moment before starting another routing request.')
    localNext = Date.now()+1500
    const response = await fetch(`https://router.project-osrm.org/route/v1/driving/${corridor}?overview=full&geometries=geojson`, {signal:AbortSignal.timeout(9000)})
    if (!response.ok) throw Error('Road routing unavailable.')
    const row = (await response.json()).routes?.[0]
    if (!row) throw Error('No drivable route found.')
    road = {line:row.geometry.coordinates.map(([lon,lat]: Point)=>[lat*1e6,lon*1e6]),meters:row.distance,seconds:row.duration}
  }
  if (!Array.isArray(road.line) || road.line.length < 2 || !Number.isFinite(road.seconds) || !Number.isFinite(road.meters)) throw Error('Road geometry unavailable.')
  try {localStorage.setItem(key,JSON.stringify({at:Date.now(),road}))} catch { /* Keep this route in memory. */ }
  return road
}

export function WorkspaceMap({wedding, connected, update, initialRoad}: {initialRoad?:boolean; wedding: Wedding; connected: boolean; update:(next:Wedding)=>Promise<void>}) {
  const node = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const layer = useRef<L.LayerGroup | null>(null)
  const cab = useRef<L.CircleMarker | null>(null)
  const [origin,setOrigin] = useState<Hub>('Train')
  const [leg,setLeg] = useState('To venue')
  const [road,setRoad] = useState<Road | undefined>(() => {
    const [a,b] = [wedding.points?.Train,wedding.points?.Hotel]
    if (!initialRoad || !a || !b) return undefined
    const key = [a,b].map(([lat,lon])=>lon/1e6+','+lat/1e6).join(';')
    const bundled = (defaultRoads as Record<string,{line:number[][];meters:number;seconds:number}>)[key]
    return bundled && {...bundled,line:bundled.line.map(([lat,lon])=>[lat,lon])}
  })
  const [progress,setProgress] = useState(0)
  const [playing,setPlaying] = useState(false)
  const [followTime,setFollowTime] = useState(false)
  const [message,setMessage] = useState('')
  const [busy,setBusy] = useState(false)
  const [gps,setGps] = useState<{point:Point; at:number}>()
  const hubs = ['Train','Flight',...Object.keys(wedding.hubs ?? {}),'Hotel']
  const titles = Object.fromEntries(hubs.map(hub=>[hub,hubName(wedding,hub)]))
  const {pickups} = buildItinerary(wedding)
  const [selected,setSelected] = useState('')
  const run = pickups.find(item=>item.cab+':'+item.at === selected)
  const mode = run?.hub ?? origin
  useEffect(() => {
    if (!node.current) return
    const instance = L.map(node.current).setView([22.5,79],5)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,
      attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'}).addTo(instance)
    map.current = instance
    layer.current = L.layerGroup().addTo(instance)
    return () => {instance.remove(); map.current=null}
  }, [])
  useEffect(() => {
    const group = layer.current
    if (!group || !map.current) return
    group.clearLayers(); cab.current=null
    const points = hubs.flatMap(hub => {
      const point=wedding.points?.[hub]
      if (!point) return []
      const caption=document.createElement('span')
      caption.textContent=titles[hub]
      L.circleMarker(degrees(point),{color:'#ad492b',radius:8}).bindTooltip(caption).addTo(group)
      return [degrees(point)]
    })
    if (gps) L.circleMarker(degrees(gps.point),{color:'#176647',radius:8}).bindTooltip('Your last known location').addTo(group)
    if (road) {
      const line=L.polyline(road.line.map(degrees),{color:'#2026d2',weight:5}).addTo(group)
      cab.current = L.circleMarker(degrees(road.line[0]),{radius:8,color:'#14283f',fillColor:'#d89532',fillOpacity:1}).addTo(group)
      map.current.fitBounds(line.getBounds(),{padding:[24,24],maxZoom:16})
    } else if (points.length) map.current.fitBounds(points,{padding:[24,24],maxZoom:14})
  }, [road,wedding.points,wedding.station,wedding.airport,wedding.hotel,wedding.hubs,gps])
  useEffect(() => {if (road) cab.current?.setLatLng(alongRoad(road.line,progress/100))},[progress,road,gps])
  useEffect(() => {
    if (!playing || !road) return
    const start = performance.now()
    let frame = 0
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
    const animate = (now: number) => {
      const value = reduced ? 100 : Math.min(100,(now-start)/100)
      setProgress(value)
      if (value < 100) frame = requestAnimationFrame(animate)
      else setPlaying(false)
    }
    frame = requestAnimationFrame(animate)
    return () => cancelAnimationFrame(frame)
  }, [playing,road])
  useEffect(() => {
    if (!followTime || !run || !road || road.seconds <= 0) return
    const duration = road.seconds*1000
    const departure = leg === 'To venue' ? run.at : run.at-duration
    const tick = () => setProgress(Math.max(0,Math.min(100,100*(Date.now()-departure)/duration)))
    tick()
    const interval = window.setInterval(tick,1000)
    return () => window.clearInterval(interval)
  }, [followTime,run?.at,road,leg])
  async function savePoints(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const points: Wedding['points']={}
    for (const hub of hubs) {
      const lat=String(form.get(hub+'lat') ?? ''), lon=String(form.get(hub+'lon') ?? '')
      if (!lat && !lon) continue
      if (!lat || !lon) return setMessage('Enter both coordinates for each location.')
      points[hub]=[Math.round(Number(lat)*1e6),Math.round(Number(lon)*1e6)]
    }
    setBusy(true)
    try {await update({...wedding,points});setRoad(undefined);setMessage('Map locations saved.')}
    catch (error) {setMessage((error as Error).message)}
    finally {setBusy(false)}
  }
  async function load() {
    setBusy(true);setPlaying(false);setFollowTime(false);setRoad(undefined);setProgress(0)
    try {
      setRoad(await roadFor(wedding,leg==='To venue'?mode:'Hotel',leg==='To venue'?'Hotel':mode,connected))
      setMessage('')
    } catch (error) {setMessage((error as Error).message)}
    finally {setBusy(false)}
  }
  return <section className="road-workspace">
    <div className="road-map" ref={node} aria-label="Wedding road map"/>
    <aside className="road-panel">
      <h2>Pickup routes</h2>
      <p>{wedding.city} · {wedding.cabs.length} vehicles</p>
      <label>Scheduled pickup<select value={selected} onChange={e=>{setSelected(e.target.value);setRoad(undefined)}}>
        <option value="">Choose a hub instead</option>{pickups.map(item=><option key={item.cab+':'+item.at} value={item.cab+':'+item.at}>
          {wedding.cabs.find(c=>c.id===item.cab)?.name} · {pickupTime(item.at)}</option>)}</select></label>
      <label>Hub<select aria-label="Hub" disabled={Boolean(run)} value={mode} onChange={e=>{setOrigin(e.target.value as Hub);setRoad(undefined)}}>
        {hubs.filter(h=>h!=="Hotel").map(h=><option key={h} value={h}>{titles[h]}</option>)}</select></label>
      <label>Direction<select value={leg} onChange={e=>{setLeg(e.target.value);setRoad(undefined)}}>
        <option>To venue</option><option>To pickup hub</option></select></label>
      <button disabled={busy} onClick={load}>Show road route</button>
      {road && <><p><strong>{(road.meters/1000).toFixed(1)} km</strong> · about {Math.ceil(road.seconds/60)} min driving</p>
        <button className="secondary" onClick={()=>{setFollowTime(false);setPlaying(!playing)}}>{playing ? "Stop preview" : "Play route preview"}</button>
        {run && <button className="secondary" onClick={()=>{setPlaying(false);setFollowTime(!followTime)}}>{followTime ? "Stop following schedule" : "Estimate position from schedule"}</button>}
        <label>Estimated route position<input type="range" min={0} max={100} value={progress} onChange={e=>{setPlaying(false);setFollowTime(false);setProgress(Number(e.target.value))}}/></label></>}
      <button className="secondary" onClick={()=>{
        if (!navigator.geolocation) return setMessage('Location sharing is unavailable.')
        navigator.geolocation.getCurrentPosition(position=>{
          setGps({point:[position.coords.latitude*1e6,position.coords.longitude*1e6],at:position.timestamp})
          setMessage('')
        },()=>setMessage('Could not read your location.'),{timeout:8000,maximumAge:0})
      }}>Locate me on this map</button>
      {gps && <p>Last known device location · {pickupTime(gps.at)} <button className="secondary" onClick={()=>setGps(undefined)}>Clear</button></p>}
      <details><summary>Map locations</summary>
      {wedding.city.trim().toLowerCase() === 'new delhi' && /ashok/i.test(wedding.hotel) && /ndls|new delhi/i.test(wedding.station) && /del|indira/i.test(wedding.airport) &&
        <button className="secondary" disabled={busy} onClick={async()=>{
          setBusy(true)
          try {await update({...wedding,points:{Train:[28642300,77219600],Flight:[28556500,77100000],Hotel:[28597400,77198100]}});setRoad(undefined);setMessage('Delhi map locations saved.')}
          catch(error){setMessage((error as Error).message)}
          finally{setBusy(false)}
        }}>Use the saved Delhi corridors</button>}<form key={JSON.stringify(wedding.points)} className="builder-form" onSubmit={savePoints}>
        {hubs.map(hub=><fieldset key={hub}><legend>{titles[hub]}</legend>
          <label>Latitude<input name={hub+'lat'} type="number" step="any" min="-90" max="90" defaultValue={wedding.points?.[hub]?.[0] === undefined ? '' : wedding.points[hub][0]/1e6}/></label>
          <label>Longitude<input name={hub+'lon'} type="number" step="any" min="-180" max="180" defaultValue={wedding.points?.[hub]?.[1] === undefined ? '' : wedding.points[hub][1]/1e6}/></label>
        </fieldset>)}<button disabled={busy}>Save map locations</button>
      </form></details>
      <p role="status">{message}</p>
    </aside>
  </section>
}
