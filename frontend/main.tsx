import {ThemeSwitch} from './theme'
import {Operations} from './operations'
import {createRoot} from 'react-dom/client'
import {useEffect,useState} from 'react'
import {QueryClient,QueryClientProvider,useQuery} from '@tanstack/react-query'
import {Warehouse,LayoutDashboard,Map,Package,Boxes,Bot,ChartNoAxesCombined,LogOut,Play,Pause,RotateCcw,Maximize2,ArrowUpRight,CheckCheck,Clock3,CodeXml,Sparkles} from 'lucide-react'
import {Account,request} from './account'
import {Floor} from './floor'
import {duration,shift,startTick,type Layout} from './shift'
import './style.css'
import './dashboard.css'
import './theme.css'
import './polish.css'

const client=new QueryClient()
const views={'Overview':LayoutDashboard,'Warehouse floor':Map,'Orders':Package,'Inventory':Boxes,'Robot fleet':Bot,'Analytics':ChartNoAxesCombined}
type View=keyof typeof views
function Workspace({account,email,exit}:{account:number,email:string,exit:()=>void}){
 const [tool,setTool]=useState('Overview')
 const [page,setPage]=useState<View|'Saved operations'>('Saved operations')
 const [tick,time]=useState(startTick)
 const [running,run]=useState(false)
 const [speed,setSpeed]=useState(1)
 const [selected,pick]=useState('R01')
 const [query,search]=useState('')
 const [filter,limit]=useState('All')
 const {data,isError,refetch}=useQuery<Layout>({queryKey:['floor'],enabled:page!=='Saved operations',queryFn:async()=>{
   const response=await request('/api/v1/warehouses/preview')
   if(!response.ok)throw Error()
   return response.json()
 }})
 const playing=running&&tick<duration
 useEffect(()=>{
   if(!playing)return
   const id=setInterval(()=>time(t=>Math.min(t+1,duration)),1000/speed)
   return ()=>clearInterval(id)
 },[playing,speed])
 function openTool(name:string){setTool(name);go('Saved operations')}
 function go(p:View|'Saved operations',f='All'){if(p==='Saved operations')run(false);setPage(p);limit(f);search('');window.scrollTo(0,0)}
 function locate(id:string){pick(id);go('Warehouse floor')}
 function renderDemo(){
 if(isError)return <button onClick={()=>refetch()}>Floor unavailable. Retry</button>
 if(!data)return <p>Loading warehouse…</p>
 const s=shift(data,tick)
 const home=page==='Overview'
 const active=s.robots.filter(r=>r.job).length
 const units=s.inventory.reduce((n,i)=>n+i.units,0)
 const metrics=[
   {name:'Open orders',value:s.orders.length-s.done,desc:s.orders.filter(o=>o.status==='Queued').length+' queued',icon:Package,page:'Orders',filter:'Open'},
   {name:'Completed',value:s.done,desc:'of '+s.orders.length+' orders',icon:CheckCheck,page:'Orders',filter:'Completed'},
   {name:'Robots picking',value:active+' / '+s.robots.length,desc:'Assigned to shelves',icon:Bot,page:'Robot fleet'},
   {name:'Stock on hand',value:units.toLocaleString('en-US'),desc:s.low+' low-stock shelves',icon:Boxes,page:'Inventory'}
 ] as const
 const match=(text:string)=>text.toLowerCase().includes(query.toLowerCase().trim())
 const orders=s.orders.filter(o=>match([o.id,o.product,o.robot,o.shelf,o.station].join(' '))&&(filter==='All'||(filter==='Open'?o.status!=='Completed':filter===o.status)))
 const stock=s.inventory.filter(c=>match(c.id+' '+c.product)&&(filter==='All'||c.units<=10))
 const clock=(t:number)=>'08:'+String(Math.floor(t/60)).padStart(2,'0')+':'+String(t%60).padStart(2,'0')
 return <>
   <div className="bar"><b><Warehouse/>{data.name}</b><span>Sample shift · Unsaved</span></div>
   <div className="content">
    <div className="controls demoNav"><label htmlFor="demo-view">Demo view</label>
     <select id="demo-view" value={page} onChange={e=>go(e.target.value as View)}>
      {(Object.keys(views) as View[]).map(view=><option key={view}>{view}</option>)}
     </select>
    </div>
    <div className="heading"><div><h1>{home?'Three-robot demo':page}</h1>{home&&<p>Play a sample shift with three robots and 54 orders.</p>}</div>
     <div className="controls">
      <b><Clock3/>{clock(tick)}</b>
      <select aria-label="Playback speed" value={speed} onChange={e=>setSpeed(+e.target.value)}>{[1,2,5].map(n=><option key={n} value={n}>{n}×</option>)}</select>
      <button title="Reset to start of shift" aria-label="Reset shift" onClick={()=>{run(false);time(0);pick('R01')}}><RotateCcw/></button>
      <button className="primary" onClick={()=>{if(tick===duration)time(0);run(!playing)}}>{playing?<Pause/>:<Play/>}{playing?'Pause':tick===duration?'Replay':'Run demo'}</button>
     </div>
    </div>
    {(home||page==='Analytics')&&<div className="metrics">{metrics.map(({name,value,desc,icon:Icon,page:p})=>
      <button key={name} onClick={()=>go(p,name==='Open orders'?'Open':name==='Completed'?'Completed':'All')}><span><Icon/>{name}</span><strong>{value}</strong><small>{desc}</small></button>)}</div>}
    {home&&<div className="launch"><div><Warehouse/><strong>Saved operations</strong></div>
     {['AI assistant','Digital twin','Forecasts','Setup'].map(name=><button key={name} onClick={()=>openTool(name)}>{name}<ArrowUpRight/></button>)}</div>}
    <div className={home?'split':''}>
    {(home||page==='Warehouse floor')&&<section>
      <h2>Warehouse floor {!home&&<button onClick={()=>openTool('Floor editor')}>Edit saved floor</button>}{home&&<button aria-label="Expand floor" onClick={()=>go('Warehouse floor')}><Maximize2/></button>}</h2>
      <Floor s={s} selected={selected} pick={pick}/>
    </section>}
    {(home||page==='Robot fleet')&&<section><h2>Robot fleet {home&&<button onClick={()=>go('Robot fleet')}>View all <ArrowUpRight/></button>}</h2>
     {s.robots.map(r=><button className="robot" key={r.id} onClick={()=>locate(r.id)}>
      <span><Bot/><b>{r.id}</b><em>{r.job?'Picking':'Idle'}</em></span>
      <small>{r.job?r.job.id+' · Shelf '+r.job.shelf:'Waiting for next pick'}</small>
      <span><meter min={0} max={100} value={r.battery}/>{r.battery}%</span>
     </button>)}
    </section>}
    {(home||page==='Orders'||page==='Inventory')&&<section>
     <h2>{home?'Active orders':page==='Orders'?'Order queue':'Shelf stock'} {home&&<button onClick={()=>go('Orders','Open')}>View open <ArrowUpRight/></button>}</h2>
     {!home&&<div className="filters"><input aria-label="Search" placeholder="Search by ID or product" value={query} onChange={e=>search(e.target.value)}/>
      <select aria-label="Filter" value={filter} onChange={e=>limit(e.target.value)}>{(page==='Orders'?['All','Open','Queued','Picking','Packing','Completed']:['All','Low stock']).map(f=><option key={f}>{f}</option>)}</select></div>}
     <div className="scroll">
      {page==='Inventory'?<table><thead><tr><th>Shelf</th><th>Product</th><th>Units</th><th>Stock</th></tr></thead><tbody>
       {stock.map(c=><tr key={c.id}><td><button onClick={()=>locate(c.id)}>{c.id}</button></td><td>{c.product}</td><td>{c.units}</td><td>{c.units<=10?'Low':'In stock'}</td></tr>)}
      </tbody></table>:<table><thead><tr><th>Order</th><th>Product</th><th>Shelf</th><th>Qty</th><th>Status</th>{!home&&<><th>Robot</th><th>Station</th></>}</tr></thead><tbody>
       {(home?orders.filter(o=>o.status!=='Completed').slice(0,5):orders).map(o=><tr key={o.id}><td>{o.id}</td><td>{o.product}</td><td><button onClick={()=>locate(o.shelf)}>{o.shelf}</button></td><td>{o.qty}</td><td><em className={o.status}>{o.status}</em></td>{!home&&<><td><button onClick={()=>locate(o.robot)}>{o.robot}</button></td><td>{o.station}</td></>}</tr>)}
      </tbody></table>}
      {(page==='Inventory'?!stock.length:home?s.done===54:!orders.length)&&<p>{home?'All orders completed.':'No matches. Try a different filter.'}</p>}
     </div>
    </section>}
    {(home||page==='Analytics')&&<section><h2>Throughput</h2><p>Completed orders per 20 seconds</p>
      <div className="chart">{s.history.map((v,i)=><div key={i} title={clock(i*20)+' · '+v+' completed'}><b>{v||''}</b><i style={{height:Math.max(2,v*16),opacity:i*20>tick?.18:1}}/></div>)}</div>
      <div className="axis"><span>08:00</span><span>08:03:40</span></div>
      <p>{Math.round(s.done/54*100)}% of shift orders fulfilled</p>
    </section>}
    </div>
   </div>
   </>
 }
 return <div className="wp">
  <aside><div className="brand"><Warehouse/>WarehousePilot</div>
   <small>WORKSPACE</small>
   <nav aria-label="Workspace">
    <button aria-current={page==='Saved operations'&&tool!=='AI assistant'?'page':undefined} onClick={()=>openTool('Overview')}><Warehouse/>Saved operations</button>
    <button aria-current={page==='Saved operations'&&tool==='AI assistant'?'page':undefined} onClick={()=>openTool('AI assistant')}><Sparkles/>AI assistant</button>
    <button aria-current={page!=='Saved operations'?'page':undefined} onClick={()=>go('Overview')}><Play/>Three-robot demo</button>
   </nav>
   <select className="mobilePages" aria-label="Workspace page"
    value={page==='Saved operations'?(tool==='AI assistant'?'AI assistant':'Saved operations'):'Three-robot demo'}
    onChange={e=>{if(e.target.value==='Three-robot demo')go('Overview');else openTool(e.target.value==='AI assistant'?'AI assistant':'Overview')}}>
    <option>Saved operations</option><option>AI assistant</option><option>Three-robot demo</option>
   </select>
   <a href="/docs" target="_blank" rel="noreferrer"><CodeXml/>API docs <ArrowUpRight/></a>
   <div className="profile"><ThemeSwitch/><span>{email[0].toUpperCase()}</span><div title={email}>{email}</div><button title="Sign out" aria-label="Sign out" onClick={exit}><LogOut/></button></div>
  </aside>
  <main>
   <div hidden={page!=='Saved operations'}>
    <Operations account={account} email={email} tool={tool} setTool={setTool} openDemo={()=>go('Overview')}/>
   </div>
   {page!=='Saved operations'&&renderDemo()}
  </main>
 </div>
}
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={client}><Account>{(user,exit)=><Workspace account={user.id} email={user.email} exit={exit}/>}</Account></QueryClientProvider>)

