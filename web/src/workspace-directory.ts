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

export function openShowcase() {
  if (!savedWorkspace(showcaseId)) localStorage.setItem('baraat.wedding.'+showcaseId,JSON.stringify({wedding:showcase,revision:1}))
  return showcaseId
}
