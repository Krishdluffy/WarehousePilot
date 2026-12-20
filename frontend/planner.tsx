import {useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {ArrowLeftRight} from 'lucide-react'
import {RouteMap} from './tracking'

type Route={stops:string[],usd:number,days:number,legs:{origin:string,destination:string,usd:number,days:number}[]}
type Result={routes:Route[],source:string}
const money=(n:number)=>'$'+n.toLocaleString('en-US')
async function get<T>(url:string,body?:object):Promise<T>{
 const res=await fetch('/api/v1/routes/'+url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
 if(!res.ok)throw Error('Could not load the route network.')
 return res.json()
}

export function Planner(){
 const [origin,from]=useState('Mumbai')
 const [destination,to]=useState('Rotterdam')
 const [priority,prefer]=useState('cost')
 const [avoid,close]=useState<string[]>([])
 const [choice,pick]=useState(0)
 const ports=useQuery({queryKey:['ports'],queryFn:()=>get<string[]>('ports'),staleTime:600000})
 const plan={origin,destination,priority,avoid}
 const result=useQuery({queryKey:['plan',plan],queryFn:()=>get<Result>('optimize',plan),retry:1})
 const routes=result.data?.routes
 const selected=routes?.[choice]??routes?.[0]
 function selectPort(label:string,value:string,other:string,set:(n:string)=>void){
  return <label>{label}<select value={value} onChange={e=>{set(e.target.value);pick(0)}}>
  {(ports.data??[value]).map(n=><option key={n} disabled={n===other||avoid.includes(n)}>{n}</option>)}</select></label>
 }
 return <section className="planner panel">
 <div className="row tools"><h2>Compare shipping routes</h2><small>{result.data?.source==='neo4j'?'Neo4j':'Sample graph'} · Dijkstra</small></div>
 <p>Sample USD rates per container and transit days. Lines show port connections only.</p>
 <div className="controls">
 {selectPort('Origin',origin,destination,from)}
 <button aria-label="Swap ports" onClick={()=>{from(destination);to(origin);pick(0)}}><ArrowLeftRight/></button>
 {selectPort('Destination',destination,origin,to)}
 <label>Optimize for<select value={priority} onChange={e=>{prefer(e.target.value);pick(0)}}><option value="cost">Lowest cost</option><option value="time">Fastest arrival</option></select></label>
 <label>Simulate closure<select value="" onChange={e=>{close([...avoid,e.target.value]);pick(0)}}><option value="" disabled>Exclude a port</option>
 {ports.data?.filter(n=>n!==origin&&n!==destination&&!avoid.includes(n)).map(n=><option key={n}>{n}</option>)}</select></label>
 </div>
 {avoid.length>0&&<div className="flex flex-wrap gap-2 mb-4">{avoid.map(n=><button className="badge s3" key={n} onClick={()=>{close(avoid.filter(x=>x!==n));pick(0)}}>{n} closed ×</button>)}<button onClick={()=>{close([]);pick(0)}}>Reset closures</button></div>}
 {result.isError||ports.isError?<p role="alert">Network unavailable. <button onClick={()=>{ports.refetch();result.refetch()}}>Retry</button></p>:
 !routes?<p>Finding routes…</p>:!selected?<p>No route remains. Reopen a port to try again.</p>:
 <><div className="options">{routes.map((r,i)=><button key={i} aria-pressed={r===selected} onClick={()=>pick(i)}>
 <small>{i?'Alternative':priority==='cost'?'Lowest cost':'Fastest arrival'}</small>
 <h2>{money(r.usd)} · {r.days} days</h2>{r.stops.join(' → ')}</button>)}</div>
 <RouteMap a={origin} b={destination} stops={selected.stops}/>
 <div className="overflow-auto"><table><thead><tr><th>Leg</th><th>USD</th><th>Transit</th></tr></thead>
 <tbody>{selected.legs.map(l=><tr key={l.origin}><td>{l.origin} → {l.destination}</td><td>{money(l.usd)}</td><td>{l.days} days</td></tr>)}</tbody></table></div></>}
 </section>
}
