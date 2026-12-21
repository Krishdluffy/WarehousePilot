import {RecoveryPanel,type Recovery,type Scenario} from './recovery'
import {useEffect,useState} from 'react'
import {request} from './account'
import {Play,Pause,RotateCcw} from 'lucide-react'
import './simulator.css'

type Incident={tick:number,robot:string,failed:boolean}
type Bot=[number,number,number,string,number|null]
type Shift={
 recovery?:Recovery
 navigation:{source:string,horizon?:number,yields?:number,recoveries?:number,algorithm:string,visits:Record<string,number>,searches:number,moves:number,waits:number}
 snapshot:string,layout:{width:number,height:number,cells:{x:number,y:number,label:string,kind:string}[]},
 jobs:{id:number,shelf:string,priority:string}[],robots:{code:string}[],
 frames:[number,number,Bot[]][],events:[number,string][],end:string
}
export function Simulator({site}:{site:string}){
 const [allocation,assign]=useState('priority')
 const [algorithm,method]=useState('cooperative')
 const [traffic,toggle]=useState(true)
 const [focus,follow]=useState(0)
 const [compare,benchmark]=useState(true)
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
 async function load(event?:Incident,disruption?:Scenario){
  const updated=event?[...events.filter(e=>e.tick<=event.tick),event]:[]
  play(false);lock(true);warn('')
  try{
   const r=await request('/api/v1/warehouses'+site+'/simulate',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({algorithm,allocation,compare:algorithm!=='cooperative'&&compare,incidents:updated,disruption,snapshot:event||disruption?data?.snapshot:undefined})})
   const body=await r.json()
   if(!r.ok){warn(body.detail);return}
   show(body);if(!event)follow(0);log(updated);seek(event?.tick??disruption?.tick??0)
  }catch{warn('Simulation unavailable. Retry in a moment.')}finally{lock(false)}
 }
 const frame=data?.frames[tick]
 const incident=data?.recovery?.event
 const mark=incident?.position&&tick>=incident.tick&&incident.until!==null&&tick<incident.until?incident.position:null
 return <section className="sim">
  <h2>Private shift simulator <button disabled={busy} onClick={()=>load()}>{busy?'Calculating…':data?'Reset from saved data':'Load shift'}</button></h2>
  <p>Uses the last saved floor and reserved orders. Playback and failures stay in this tab. Saved stock and orders are unchanged.</p>
  <div className="simbar">
    <label>Task allocation <select aria-label="Task allocation" disabled={busy} value={allocation} onChange={e=>{assign(e.target.value);play(false);show(undefined);seek(0)}}>
      <option value="priority">Priority queue</option><option value="hungarian">Hungarian</option><option value="ortools">OR-Tools min-cost flow</option>
    </select></label>
    <label>Routing <select disabled={busy} aria-label="Routing algorithm" value={algorithm} onChange={e=>{method(e.target.value);play(false);show(undefined);seek(0)}}>
      <option value="cooperative">Cooperative A* (space-time)</option><option value="astar">A* (Manhattan)</option><option value="dijkstra">Dijkstra</option>
    </select></label>
    {algorithm==='cooperative'?<label><input type="checkbox" checked={traffic} onChange={e=>toggle(e.target.checked)}/>Fleet paths</label>:<label><input type="checkbox" checked={compare} disabled={busy} onChange={e=>{benchmark(e.target.checked);play(false);show(undefined);seek(0)}}/> Compare both algorithms</label>}
  </div>
  <p>Changing allocation or routing clears playback. Load the shift again to apply them.</p>
  {allocation!=='priority'&&<p>Matches idle robots using floor distance, battery, priority and shelf traffic. {allocation==='ortools'?'OR-Tools also spreads simultaneous picks across shelves.':''}</p>}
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
   <div className="simstats"><b>{frame[0]} / {data.jobs.length-(incident&&tick<incident.tick?incident.extra:0)} packed</b><b>{frame[1]} units packed</b><b>{tick?Math.round(frame[0]*3600/tick):0} orders/hour</b></div>
   {events.length?<p>Reset the shift to compare recovery strategies.</p>:<RecoveryPanel result={data.recovery} tick={tick} disabled={busy||tick===last}
    cells={data.layout.cells} robots={data.robots.map(r=>r.code)} run={scenario=>load(undefined,scenario)}/>}
   <h3>Navigation &middot; {data.navigation.source}</h3>
   <div className="simstats">
    {Object.entries(data.navigation.visits).map(([k,v])=><b key={k}>{k==='cooperative'?'Space-time A*':k==='astar'?'A*':'Dijkstra'} &middot; {v.toLocaleString()} states examined</b>)}
   </div>
   <p>Full shift &middot; {data.navigation.searches.toLocaleString()} route requests &middot; {data.navigation.waits} waits for a clear path. {data.navigation.horizon?'Priority rotates and favors waiting robots.':'Comparison uses identical requests.'}</p>
   {data.navigation.horizon&&<div className="simstats">
     <b>{data.navigation.horizon}s reservation window</b>
     <b>{data.navigation.yields} yield maneuvers</b>
     <b>{data.navigation.recoveries} moves after extended waits</b>
   </div>}
   <div className="simbar"><label>Highlight route <select aria-label="Highlight route" value={focus} onChange={e=>follow(Number(e.target.value))}>
    {data.robots.map((r,i)=><option key={r.code} value={i}>{r.code}</option>)}
   </select></label><small>Selected: next 12s {traffic&&data.navigation.horizon?' / Fleet: next 6s':''}</small></div>
   <div className="simmap"><div style={{aspectRatio:data.layout.width+'/'+data.layout.height,minWidth:data.layout.width*35}}>
    <svg aria-hidden="true" className="trail" viewBox={'0 0 '+data.layout.width+' '+data.layout.height}>
     {traffic&&data.navigation.horizon&&data.robots.map((r,i)=>i!==focus&&<polyline key={r.code} fill="none" stroke="#038975" strokeWidth=".11" strokeOpacity=".75" strokeLinejoin="round"
       points={data.frames.slice(tick,tick+7).map(f=>[f[2][i][0]+.5,f[2][i][1]+.5].join(',')).join(' ')}/> )}
     <polyline fill="none"  stroke="#5943de" strokeWidth=".14" strokeDasharray=".24 .12" strokeLinejoin="round"
      points={data.frames.slice(tick,tick+13).map(f=>[f[2][focus][0]+.5,f[2][focus][1]+.5].join(',')).join(' ')}/>
    </svg>
    {[...data.layout.cells.filter(c=>c.kind!=='Robot'),...frame[2].map(([x,y,,state],i)=>({x,y,kind:state==='maintenance'?'Offline':'Robot',label:data.robots[i].code}))].map((c,i)=>
     <span key={i} className={c.kind+(['Robot','Offline'].includes(c.kind)&&c.label===data.robots[focus].code?' focused':'')} title={c.kind+' '+c.label} style={{width:100/data.layout.width+'%',height:100/data.layout.height+'%',left:100*c.x/data.layout.width+'%',top:100*c.y/data.layout.height+'%'}}>{c.label}</span>)}
    {mark&&<span className="Offline" title="Disruption" style={{left:100*mark[0]/data.layout.width+'%',top:100*mark[1]/data.layout.height+'%',width:100/data.layout.width+'%',height:100/data.layout.height+'%'}}>X</span>}
   </div></div>
   <p>Violet robots · Red offline · Green charging stations · Amber packing · Blue dispatch</p>
   <div className="scroll"><table><thead><tr><th>Robot</th><th>State</th><th>Battery</th><th>Assignment</th><th>Simulate</th></tr></thead><tbody>
    {frame[2].map(([,,battery,state,index],i)=>{
     const job=index===null?null:data.jobs[index],code=data.robots[i].code,failed=state==='maintenance'
     return <tr key={code}><td>{code}</td><td>{state}</td><td>{battery}%</td><td>{job?'#'+job.id+' · '+job.shelf+' · '+job.priority:'—'}</td>
     <td><button disabled={!!data.recovery||busy||events.length>=20||tick===1500||frame[0]===data.jobs.length} onClick={()=>load({tick,robot:code,failed:!failed})}>{failed?'Restore':'Disable'} {code}</button></td></tr>
    })}
   </tbody></table></div>
   {events.length>=20&&<p>Incident limit reached. Reset to start another experiment.</p>}
   <h3>Recent events</h3>
   {data.events.filter(([t])=>t<=tick).slice(-5).reverse().map(([t,msg],i)=><p key={i}>{t}s · {msg}</p>)}
   {!data.events.some(([t])=>t<=tick)&&<p>No events yet.</p>}
  </>}
 </section>
}
