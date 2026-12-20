import {useEffect,useState} from 'react'
import {request} from './account'
import {Play,Pause,RotateCcw} from 'lucide-react'
import './simulator.css'

type Incident={tick:number,robot:string,failed:boolean}
type Bot=[number,number,number,string,number|null]
type Shift={
 snapshot:string,layout:{width:number,height:number,cells:{x:number,y:number,label:string,kind:string}[]},
 jobs:{id:number,shelf:string,priority:string}[],robots:{code:string}[],
 frames:[number,number,Bot[]][],events:[number,string][],end:string
}
export function Simulator({site}:{site:string}){
 const [data,show]=useState<Shift>()
 const [events,log]=useState<Incident[]>([])
 const [tick,seek]=useState(0)
 const [speed,rate]=useState(5)
 const [running,play]=useState(false)
 const [busy,lock]=useState(false)
 const [error,warn]=useState('')
 const last=(data?.frames.length??1)-1
 const playing=running&&tick<last
 useEffect(()=>{
  if(!playing)return
  const timer=setInterval(()=>seek(t=>Math.min(t+1,last)),1000/speed)
  return ()=>clearInterval(timer)
 },[playing,last,speed])
 async function load(event?:Incident){
  const updated=event?[...events.filter(e=>e.tick<=event.tick),event]:[]
  play(false);lock(true);warn('')
  try{
   const r=await request('/api/v1/warehouses'+site+'/simulate',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({incidents:updated,snapshot:event?data?.snapshot:undefined})})
   const body=await r.json()
   if(!r.ok){warn(body.detail);return}
   show(body);log(updated);seek(event?event.tick:0)
  }catch{warn('Simulation unavailable. Retry in a moment.')}finally{lock(false)}
 }
 const frame=data?.frames[tick]
 return <section className="sim">
  <h2>Shift simulator <button disabled={busy} onClick={()=>load()}>{busy?'Calculating…':data?'Reset from saved data':'Load shift'}</button></h2>
  <p>Uses the last saved floor and reserved orders. Playback and failures stay in this tab. Saved stock and orders are unchanged.</p>
  {error&&<div role="alert">{error}</div>}
  {data&&frame&&<>
   <div className="simbar">
    <button disabled={busy} onClick={()=>{if(tick===last)seek(0);play(!playing)}}>{playing?<Pause/>:<Play/>}{playing?'Pause':tick===last?'Replay':tick?'Resume':'Start shift'}</button>
    <button disabled={busy} onClick={()=>{play(false);seek(0)}}><RotateCcw/>Rewind</button>
    <select aria-label="Simulation speed" value={speed} onChange={e=>rate(+e.target.value)}>{[1,5,10,20].map(n=><option key={n} value={n}>{n}×</option>)}</select>
    <b>{Math.floor(tick/60)}:{String(tick%60).padStart(2,'0')}</b>
    <span>{tick===last?data.end:playing?'Running':'Paused'}</span>
   </div>
   <input type="range" aria-label="Simulation second" min={0} max={last} value={tick} disabled={busy} onChange={e=>{play(false);seek(+e.target.value)}}/>
   <div className="simstats"><b>{frame[0]} / {data.jobs.length} packed</b><b>{frame[1]} units packed</b><b>{tick?Math.round(frame[0]*3600/tick):0} orders/hour</b></div>
   <div className="simmap"><div style={{aspectRatio:data.layout.width+'/'+data.layout.height,minWidth:data.layout.width*35}}>
    {[...data.layout.cells.filter(c=>c.kind!=='Robot'),...frame[2].map(([x,y,,state],i)=>({x,y,kind:state==='maintenance'?'Offline':'Robot',label:data.robots[i].code}))].map((c,i)=>
     <span key={i} className={c.kind} title={c.kind+' '+c.label} style={{width:100/data.layout.width+'%',height:100/data.layout.height+'%',left:100*c.x/data.layout.width+'%',top:100*c.y/data.layout.height+'%'}}>{c.label}</span>)}
   </div></div>
   <p>Violet robots · Red offline · Green charging stations · Amber packing · Blue dispatch</p>
   <div className="scroll"><table><thead><tr><th>Robot</th><th>State</th><th>Battery</th><th>Assignment</th><th>Simulate</th></tr></thead><tbody>
    {frame[2].map(([,,battery,state,index],i)=>{
     const job=index===null?null:data.jobs[index],code=data.robots[i].code,failed=state==='maintenance'
     return <tr key={code}><td>{code}</td><td>{state}</td><td>{battery}%</td><td>{job?'#'+job.id+' · '+job.shelf+' · '+job.priority:'—'}</td>
     <td><button disabled={busy||events.length>=20||tick===1500||frame[0]===data.jobs.length} onClick={()=>load({tick,robot:code,failed:!failed})}>{failed?'Restore':'Disable'} {code}</button></td></tr>
    })}
   </tbody></table></div>
   {events.length>=20&&<p>Incident limit reached. Reset to start another experiment.</p>}
   <h3>Recent events</h3>
   {data.events.filter(([t])=>t<=tick).slice(-5).reverse().map(([t,msg],i)=><p key={i}>{t}s · {msg}</p>)}
   {!data.events.some(([t])=>t<=tick)&&<p>No events yet.</p>}
  </>}
 </section>
}
