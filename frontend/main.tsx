import {Assistant} from './assistant'
import {Sparkles} from 'lucide-react'
import {Planner} from './planner'
import {Route} from 'lucide-react'
import {Monitor} from './monitor'
import {Tracking} from './tracking'
import {ports as portList} from './ports'
import {Map as MapIcon} from 'lucide-react'
import {Account,Identity,request} from './account'
import {Details} from './details'
import {useState} from 'react'
import {createRoot} from 'react-dom/client'
import {QueryClient,QueryClientProvider,useQuery,useMutation} from '@tanstack/react-query'
import * as Dialog from '@radix-ui/react-dialog'
import {BarChart,Bar,CartesianGrid,Tooltip,XAxis,YAxis,ResponsiveContainer} from 'recharts'
import {Ship,LayoutDashboard,Boxes,CodeXml,Sun,Moon,Plus,Search,ArrowRight,Clock3,CalendarCheck,TriangleAlert,X,Anchor,ArrowUpRight} from 'lucide-react'
import {Button} from './button'
import './style.css'

type Shipment={id:number,origin:string,destination:string,eta:string,status:string}
const api='/api/v1/shipments'
const client=new QueryClient()
const labels=['All shipments','Due soon','Scheduled','Past ETA','Delivered']
const icons=[Boxes,Clock3,CalendarCheck,TriangleAlert]
const reference=(id:number)=>'SHP-'+String(id).padStart(4,'0')
const dateText=(s:string)=>new Date(s+'T12:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})
const day=86400000

function AddShipment(){
 const [open,setOpen]=useState(false)
 const save=useMutation({
   mutationFn:async(data:FormData)=>{
     const res=await request(api,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(data))})
     if(!res.ok)throw Error(res.status===422?'Enter two different ports and a valid arrival date.':'Unable to save shipment.')
     return await res.json() as Shipment
   },
   onSuccess:row=>{
     client.setQueryData<Shipment[]>(['shipments'],old=>[row,...(old??[]).filter(r=>r.id!==row.id)])
     client.invalidateQueries({queryKey:['shipments']})
     setOpen(false)
   }
 })
 return <Dialog.Root open={open} onOpenChange={v=>{if(!save.isPending){save.reset();setOpen(v)}}}>
 <Dialog.Trigger asChild><Button><Plus/>Add shipment</Button></Dialog.Trigger>
 <Dialog.Portal><Dialog.Overlay className="fixed inset-0 bg-slate-950/55"/>
 <Dialog.Content className="modal panel">
 <div className="row"><Dialog.Title>Add shipment</Dialog.Title><Dialog.Close aria-label="Close"><X/></Dialog.Close></div>
 <Dialog.Description>Enter the route and expected arrival date.</Dialog.Description>
 <form onSubmit={e=>{e.preventDefault();save.mutate(new FormData(e.currentTarget))}}>
 {['origin','destination','eta'].map((key,i)=><label key={key}>{['Origin port','Destination port','Expected arrival'][i]}
 <input list={i===2?undefined:'ports'} name={key} type={i===2?'date':'text'} minLength={2} maxLength={80} required placeholder={['Mumbai','Dubai'][i]}/></label>)}
 <datalist id="ports">{Object.keys(portList).sort().map(n=><option key={n} value={n}/>)}</datalist>{save.isError&&<p role="alert">{save.error instanceof TypeError?'Connection lost. Refresh the register before retrying.':save.error.message}</p>}
 <div className="flex gap-3 justify-end"><Dialog.Close asChild><Button type="button" variant="outline">Cancel</Button></Dialog.Close><Button disabled={save.isPending}>{save.isPending?'Saving…':'Save shipment'}</Button></div>
 </form></Dialog.Content></Dialog.Portal></Dialog.Root>
}

function App({user,exit}:{user:{id:number,email:string,role:string},exit:()=>void}){
 const [dark,setDark]=useState(document.documentElement.classList.contains('dark'))
 const [tracking,track]=useState<number|null>(null); const [register,setRegister]=useState(false)
 const [search,setSearch]=useState('')
 const [filter,setFilter]=useState(0)
 const [range,setRange]=useState(7)
 const {data=[],isPending,isError,refetch}=useQuery<Shipment[]>({queryKey:['shipments'],refetchInterval:60000,queryFn:async()=>{
   const res=await request(api)
   if(!res.ok)throw Error()
   return res.json()
 }})
 const now=new Date()
 const today=Date.UTC(now.getFullYear(),now.getMonth(),now.getDate())
 const rows=data.map(r=>{
   const days=(Date.parse(r.eta)-today)/day
   return {...r,days,bucket:r.status==="delivered"?4:days<0?3:days<7?1:2}
 })
 const visible=rows.filter(r=>(!filter||r.bucket===filter)&&[reference(r.id),r.origin,r.destination].join(' ').toLowerCase().includes(search.trim().toLowerCase()))
 const chart=Array.from({length:range},(_,i)=>({
   name:new Date(today+i*day).toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'}),
   Shipments:rows.filter(r=>r.bucket!==4&&r.days===i).length
 }))
 const ports=new Map<string,number>()
 rows.forEach(r=>ports.set(r.destination,(ports.get(r.destination)??0)+1))
 const top=[...ports].sort((a,b)=>b[1]-a[1]).slice(0,4)
 function navigate(next:boolean){track(null);setRegister(next);setSearch('');setFilter(0)}
 return <>
 <aside><strong><Ship/>FreightPilot</strong>
 <nav><button className={tracking===null&&!register?'active':''} onClick={()=>navigate(false)}><LayoutDashboard/>Overview</button>
 <button className={tracking===null&&register?'active':''} onClick={()=>navigate(true)}><Boxes/>Shipments</button>
 <button className={tracking!==null&&tracking>=-1?'active':''} onClick={()=>track(-1)}><MapIcon/>Tracking map</button><button className={tracking===-2?'active':''} onClick={()=>track(-2)}><Route/>Route planner</button><button className={tracking===-3?'active':''} onClick={()=>track(-3)}><Sparkles/>Assistant</button><a href="/docs" target="_blank"><CodeXml/>API docs<ArrowUpRight/></a></nav>
 <footer>Private workspace</footer></aside>
 <main>
 <header className="row"><Identity user={user} exit={exit}/>
 <button aria-label="Toggle theme" onClick={()=>{
 document.documentElement.classList.toggle('dark',!dark);localStorage.setItem('theme',dark?'light':'dark');setDark(!dark)
 }}>{dark?<Sun/>:<Moon/>}</button></header>
 <div className="row intro"><div><h1>{tracking===-3?'Assistant':tracking===-2?'Route planner':tracking!==null?'Tracking map':register?'Shipments':'Shipment overview'}</h1><p>{now.toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'long',year:'numeric'})}</p></div><AddShipment/></div>
 {isError&&<div role="alert">Unable to refresh shipments. <button onClick={()=>refetch()}>Retry</button></div>}
 {isPending?<p>Loading shipments…</p>:tracking===-3?<Assistant/>:tracking===-2?<Planner/>:tracking!==null?<Tracking key={tracking} rows={rows} initial={tracking===-1?undefined:tracking}/>:<>
 {!register&&<>
 <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">{labels.slice(0,4).map((label,i)=>{
 const Icon=icons[i]
 return <button key={label} aria-pressed={filter===i} className={'panel metric s'+i} onClick={()=>setFilter(i===filter?0:i)}>
 <span className="row">{label}<i><Icon/></i></span><strong>{rows.filter(r=>!i||r.bucket===i).length}</strong>
 <small>{['In the register','Today + next 6 days','7 or more days away','Before today'][i]}</small></button>
 })}</div>
 <Monitor open={track}/><div className="charts"><section className="panel"><div className="row"><h2>Expected arrivals</h2><select aria-label="Chart period" value={range} onChange={e=>setRange(+e.target.value)}><option value="7">7 days</option><option value="14">14 days</option></select></div>
 <ResponsiveContainer width="100%" height={175}><BarChart data={chart} margin={{top:18,right:8}}>
 <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 4"/>
 <XAxis dataKey="name" interval="preserveStartEnd" tickLine={false} axisLine={false} fontSize={11}/>
 <YAxis width={24} allowDecimals={false} tickLine={false} axisLine={false} domain={[0,(max:number)=>Math.max(1,max)]}/>
 <Tooltip cursor={{fill:'var(--paper)'}} contentStyle={{background:'var(--card)',borderColor:'var(--line)'}}/>
 <Bar dataKey="Shipments" fill="#0da593" radius={[5,5,0,0]} maxBarSize={36}/></BarChart></ResponsiveContainer>
 {!chart.some(d=>d.Shipments)&&<small>No arrivals expected in this period.</small>}</section>
 <section className="panel"><div className="row"><h2>Top destinations</h2><Anchor/></div>
 {top.map(([port,n])=><div key={port} className="port"><div className="row"><span>{port}</span><b>{n}</b></div><div><div style={{width:n*100/rows.length+'%'}}/></div></div>)}
 {!top.length&&<p>Add a shipment to see destination counts.</p>}</section></div></>}
 <section className="panel"><div className="row tools"><h2>Shipment register <small>({visible.length})</small></h2>
 <div className="flex flex-wrap gap-2"><label className="search"><Search/><input aria-label="Search shipments" placeholder="Search ID or port" value={search} onChange={e=>setSearch(e.target.value)}/></label>
 <select aria-label="ETA status" value={filter} onChange={e=>setFilter(+e.target.value)}>{labels.map((l,i)=><option key={l} value={i}>{l}</option>)}</select></div></div>
 <div className="overflow-auto"><table><thead><tr><th>Shipment ID</th><th>Route</th><th>Expected arrival</th><th>Status</th><th>ETA status</th><th>Actions</th></tr></thead>
 <tbody>{visible.map(r=><tr key={r.id}><td><b>{reference(r.id)}</b></td><td><div className="flex items-center gap-3">{r.origin}<ArrowRight/>{r.destination}</div></td><td>{dateText(r.eta)}</td><td className="capitalize">{r.status.replace('_',' ')}</td><td><span className={'badge s'+r.bucket}>{r.bucket===4?'Closed':labels[r.bucket]}</span></td><td><button className="mr-4 underline" onClick={()=>track(r.id)}>Map</button><Details row={r}/></td></tr>)}</tbody></table></div>
 {!visible.length&&<p className="text-center py-6">{rows.length?'No shipments match your filters.':'Add your first shipment to begin.'}</p>}
 <small>ETA status is based on dates only. Shipment status is updated manually.</small></section></>}
 </main></>
}
if(localStorage.getItem('theme')==='dark')document.documentElement.classList.add('dark')
createRoot(document.getElementById('root')!).render(location.protocol==='file:'?<a href="http://127.0.0.1:8010/">Open FreightPilot through the local server</a>:<QueryClientProvider client={client}><Account>{(user,exit)=><App user={user} exit={exit}/>}</Account></QueryClientProvider>)






