import type {Family,Wedding} from './wedding-plan'
import type {Workspace} from './wedding-api'

export const showcaseId = 'f51c240a-6214-466c-b2c5-cc2718699b90'
const arrival = {people:2,bags:1,priority:false,accessible:false,wait:50,serviceDate:'2026-12-19'}
const showcase: Wedding = {
  id:showcaseId, name:'Ananya & Aryan Wedding', city:'New Delhi', hotel:'The Ashok, Chanakyapuri',
  station:'New Delhi Railway Station (NDLS)', airport:'IGI Airport, Terminal 3 (DEL)',
  trainMinutes:35,flightMinutes:60,points:{Train:[28642300,77219600],Flight:[28556500,77100000],Hotel:[28597400,77198100]},
  cabs:[
    {id:'86d9432d-5550-415f-a199-411497883180',name:'Station Cab',driver:'Simran',seats:6,bags:5,accessible:true,available:'2026-12-20T03:30'},
    {id:'7ed38706-4ed3-49c7-a291-1f5b8749e371',name:'Airport Cab',driver:'Kabir',seats:6,bags:5,accessible:true,available:'2026-12-20T02:00'},
  ],
  families:[
    {...arrival,id:'b6e0f407-69c5-4ef7-9418-d42aa2ac0b11',name:'Sharma',mode:'Train',service:'12919',arrival:'2026-12-20T04:15',gate:'Ajmeri Gate'},
    {...arrival,id:'b6e0f407-69c5-4ef7-9418-d42aa2ac0b12',name:'Mehta',mode:'Train',service:'12919',arrival:'2026-12-20T04:15',gate:'Ajmeri Gate'},
    {...arrival,id:'b6e0f407-69c5-4ef7-9418-d42aa2ac0b13',name:'Kapoor',mode:'Flight',service:'IX2226',arrival:'2026-12-20T02:45',gate:'T3 Arrivals'},
  ] satisfies Family[],
  desks:[],
}

export function savedWorkspace(id: string): Workspace | null {
  try {return JSON.parse(localStorage.getItem('baraat.wedding.'+id) ?? 'null')}
  catch {return null}
}

export function savedWeddings() {
  return Object.keys(localStorage).filter(key=>key.startsWith('baraat.wedding.')).flatMap(key=>{
    const workspace = savedWorkspace(key.slice('baraat.wedding.'.length))
    return workspace?.wedding?.name ? [workspace] : []
  })
}

export const festivalId = 'ebd85499-23b0-4d3c-9947-5b2ba6956bd4'
const seedId = (n:number)=>'ebd85499-23b0-4d3c-9947-'+String(n).padStart(12,'0')
const services = ['12919','12002','12424','12302','IX2226','AI101','6E246','UK995']
const festival: Wedding = {
  ...showcase, id:festivalId, name:'Ishaan & Meera Wedding',
  hubs:{NZM:{name:'Hazrat Nizamuddin (NZM)',minutes:35},ANVT:{name:'Anand Vihar Terminal (ANVT)',minutes:55}},
  points:{...showcase.points,NZM:[28588970,77253520],ANVT:[28648850,77315500]},
  cabs:Array.from({length:16},(_,i)=>({
    id:seedId(i+1),name:'Cab '+String(i+1).padStart(2,'0'),driver:'Driver '+(i+1),
    seats:i%3===0?6:4,bags:i%3===0?6:4,accessible:i%4===0,available:'2026-12-20T04:00',
  })),
  families:Array.from({length:24},(_,i)=>{
    const group=i%services.length
    return {...arrival,id:seedId(100+i),name:'Family '+String(i+1).padStart(2,'0'),people:1,bags:i%4===0?1:0,
      mode:group<4?'Train':'Flight',service:services[group],arrival:'2026-12-20T'+String(5+group).padStart(2,'0')+':15',
      serviceDate:'2026-12-20',hub:group===1?'NZM':group===2?'ANVT':group<4?'Train':'Flight',
      gate:['Ajmeri Gate','Sarai Kale Khan exit','Main forecourt','Paharganj exit','T3 Pillar 4','T3 Pillar 6','T3 Pillar 8','T3 Pillar 10'][group],priority:i%5===0,accessible:i%8===0}
  }),
  desks:['Station Desk','Airport Desk','Hotel','Roaming'].map((post,i)=>({
    id:seedId(200+i),name:['Riya','Kabir','Mansi','Vikram'][i],post,phone:'000000000'+(i+1),
  })),
}
export const examples = [showcase,festival]

export function openExample(id:string) {
  const wedding=examples.find(item=>item.id===id)
  const existing = savedWorkspace(id)
  if (id === festivalId && existing && !existing.wedding.hubs) {
    localStorage.setItem('baraat.wedding.'+id,JSON.stringify({revision:existing.revision+1,wedding:{
      ...existing.wedding,hubs:festival.hubs,points:{...festival.points,...existing.wedding.points},
      families:existing.wedding.families.map(family=>{
        const original=festival.families.find(item=>item.id===family.id && item.service===family.service)
        return original ? {...family,hub:original.hub,gate:['Ajmeri Gate','T3 Arrivals'].includes(family.gate)?original.gate:family.gate} : family
      }),
    }}))
  }
  if (wedding && !existing) localStorage.setItem('baraat.wedding.'+id,JSON.stringify({wedding,revision:1}))
}
