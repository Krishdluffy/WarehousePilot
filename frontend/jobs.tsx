import {useQuery,useQueryClient} from '@tanstack/react-query'
import {useState} from 'react'
import {request} from './account'

const names={allocation:'Task allocation benchmark',simulation:'Shift report',benchmark:'Routing benchmark',breakdown:'Breakdown comparison',inventory:'Inventory report',batch:'Create reserved orders'}
type Report={packed:number,orders:number,units:number,seconds:number,waits:number,end:string}
type Job={id:string,kind:keyof typeof names,status:string,progress:number,created:number,attempts:number,result:Record<string,Report|number|string>}
const active=(job:Job)=>['queued','running','retrying'].includes(job.status)

export function Jobs({site,control}:{site:string,control:boolean}){
 const [kind,choose]=useState<keyof typeof names>('simulation')
 const [busy,lock]=useState(false)
 const [message,warn]=useState('')
 const url='/api/v1/warehouses'+site+'/jobs'
 const cache=useQueryClient()
 const {data,error,refetch}=useQuery<Job[]>({queryKey:['jobs',site],queryFn:async()=>{
   const r=await request(url)
   if(!r.ok)throw Error()
   const rows:Job[]=await r.json()
   const previous=cache.getQueryData<Job[]>(['jobs',site])
   if(rows.some(j=>j.kind==='batch'&&j.status==='completed'&&previous?.find(old=>old.id===j.id)?.status!=='completed')){
     cache.invalidateQueries({queryKey:['records',Number(site.slice(1))]})
   }
   return rows
 },refetchInterval:q=>q.state.data?.some(active)?2500:30000})
 async function send(id?:string){
   if(!id&&kind==='batch'&&!confirm('Reserve one unit each from up to ten stocked products? This changes your saved inventory.'))return
   lock(true);warn('')
   try{
    const r=await request(url+(id?'/'+id+'/cancel':''),{method:'POST',headers:{'Content-Type':'application/json'},body:id?undefined:JSON.stringify({kind})})
    if(!r.ok)warn((await r.json()).detail)
    await refetch()
   }catch{warn('Check job history before retrying.')}
   finally{lock(false)}
 }
 return <section className="sim">
  <h2>Background jobs <button onClick={()=>refetch()}>Refresh</button></h2>
  <p>Jobs wait when the worker is offline. The local worker stops after 30 idle minutes. Reports use the saved warehouse when processing begins.</p>
  {control&&<div className="simbar">
   <select aria-label="Job type" value={kind} onChange={e=>choose(e.target.value as keyof typeof names)}>
    {Object.entries(names).map(([k,v])=><option key={k} value={k}>{v}</option>)}
   </select>
   <button disabled={busy||!data||data.some(active)} onClick={()=>send()}>Queue job</button>
  </div>}
  {kind==='batch'&&<p>Creates up to 10 saved orders and reserves one unit per product.</p>}
  {(message||error)&&<p role="alert">{message||'Could not load job history.'}</p>}
  {data?.length===0&&<p>No jobs yet.</p>}
  {data?.map(j=><details key={j.id} className="py-2 border-b border-slate-400/25">
    <summary className="cursor-pointer">{names[j.kind]} · {j.status} {active(j)?j.progress+'%':''} · {new Date(j.created*1000).toLocaleString()}</summary>
    <p>Attempts: {j.attempts}</p>
    {control&&active(j)&&<button disabled={busy} onClick={()=>send(j.id)}>Cancel job</button>}
    {Object.entries(j.result).map(([k,v])=>typeof v==='object'?<p key={k}><strong>{k}</strong> · {v.packed}/{v.orders} packed · {v.units} units · {v.seconds}s · {v.waits} waits · {v.end}</p>:<p key={k}>{k.replaceAll('_',' ')}: {v}</p>)}
  </details>)}
 </section>
}
