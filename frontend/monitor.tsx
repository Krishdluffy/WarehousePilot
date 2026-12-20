import {useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {request} from './account'
import {Button} from './button'

type Report={state:string,checked_at?:string,overdue?:number[]}

export function Monitor({open}:{open:(id:number)=>void}){
 const [until,setUntil]=useState(0)
 const [previous,remember]=useState<string>()
 const [error,show]=useState('')
 const url='/api/v1/monitor'
 const {data,isError}=useQuery<Report>({
   queryKey:['monitor'],retry:false,
   queryFn:async()=>{
     const res=await request(url)
     if(!res.ok)throw Error()
     return res.json()
   },
   refetchInterval:q=>q.state.data?.state==='disabled'?false:
     until>Date.now()&&previous===q.state.data?.checked_at?2000:60000
 })
 if(!data&&!isError||data?.state==='disabled')return null
 const pending=until>Date.now()&&previous===data?.checked_at
 const unavailable=isError||data?.state==='unavailable'
 async function refresh(){
   show('');remember(data?.checked_at);setUntil(Date.now()+30000)
   try{
     const result=await request(url+'/refresh',{method:'POST'})
     if(!result.ok)throw Error(result.status===429?'Wait 30 seconds before checking again.':'Queue unavailable. Try again later.')
   }catch(e){setUntil(0);show(e instanceof Error?e.message:'Could not queue check.')}
 }
 return <section className="panel my-4">
 <div className="row tools"><div><h2>ETA alerts</h2>
 <p>{unavailable?'Monitor unavailable':data?.checked_at?'Checked '+new Date(data.checked_at).toLocaleString()+' · ETA dates use UTC':'Waiting for the first check'}</p></div>
 <Button disabled={pending} onClick={refresh}>{pending?'Checking…':'Check now'}</Button></div>
 {error&&<p role="alert">{error}</p>}
 {!pending&&until>0&&previous===data?.checked_at&&<p>Check still pending. Results refresh automatically.</p>}
 {data?.overdue&&<div className="flex flex-wrap gap-3 mt-3">
 {data.overdue.length===0?'No open shipments past ETA.':'Past ETA at last check'}
 {data.overdue.map(id=><button className="underline font-semibold" key={id} onClick={()=>open(id)}>SHP-{String(id).padStart(4,'0')}</button>)}</div>}
 </section>
}
