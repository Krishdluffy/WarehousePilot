import {useEffect,useState} from 'react'
import {Radio} from 'lucide-react'
import {request} from './account'

type Cell={x:number,y:number,kind:string,label:string}
type State={
 backend:string,version:string,tick:number,last:number,speed:number,playing:boolean,end:string,
 layout:{width:number,height:number,cells:Cell[]},jobs:number[],codes:string[],
 frame:[number,number,[number,number,number,string,number|null][]]
}
export function LiveShift({site,control}:{site:string,control:boolean}){
 const [joined,join]=useState(false)
 const [status,setStatus]=useState('')
 const [state,sync]=useState<State>()
 const [busy,lock]=useState(false)
 const [error,warn]=useState('')
 const url='/api/v1/warehouses'+site+'/live'
 useEffect(()=>{
   if(!joined)return
   let disposed=false,ws:WebSocket,retry=0,timer:number,watchdog:number
   function connect(){
     setStatus(retry?'Reconnecting':'Connecting')
     ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+url)
     ws.onmessage=event=>{
       if(disposed)return
       const next=JSON.parse(event.data)
       sync(prev=>next.version?{...prev,...next}:next)
       setStatus('Connected')
       retry=0
       clearTimeout(watchdog)
       watchdog=window.setTimeout(()=>ws.close(),25000)
     }
     ws.onclose=e=>{
       clearTimeout(watchdog)
       if(disposed)return
       if(e.code===1008){join(false);sync(undefined);warn('Access ended. Refresh and sign in again.');return}
       setStatus('Reconnecting')
       timer=window.setTimeout(connect,Math.min(10000,1000*2**retry++))
     }
   }
   connect()
   return ()=>{disposed=true;clearTimeout(timer);clearTimeout(watchdog);ws.close()}
 },[joined,url])
 async function send(action:string,speed=state?.speed||5){
   if(!state||busy)return
   if(action==='load'&&state.version&&!confirm('Replace the shared shift for everyone watching?'))return
   lock(true);warn('')
   try{
     const response=await request(url,{method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({version:state.version,action,speed})})
     if(!response.ok)warn((await response.json()).detail)
   }catch{warn('Command could not be confirmed. Check the shared clock.')}
   finally{lock(false)}
 }
 const s=state?.version?state:undefined
 return <section className="sim">
  <h2><Radio/>Shared shift <button onClick={()=>{join(!joined);sync(undefined);warn('');setStatus('Connecting')}}>{joined?'Leave':'Join live'}</button></h2>
  <p>Watch the same cooperative simulation with your warehouse team. Leaving keeps the shared clock running. Saved orders and inventory stay unchanged.</p>
  {error&&<div role="alert">{error}</div>}
  {joined&&<>
   <div className="simbar"><b>{status}</b>{state&&<span>{state.backend} · {control?'Controller':'Viewer'}</span>}
    {s&&<b>{Math.floor(s.tick/60)}:{String(s.tick%60).padStart(2,'0')} · {s.tick===s.last?s.end:s.playing?'Playing':'Paused'} · {s.speed}×</b>}
   </div>
   {control&&state&&<fieldset disabled={busy||status!=='Connected'} className="simbar">
     <button onClick={()=>send('load')}>{s?'Replace shift':'Load shared shift'}</button>
     {s&&<>
      <button onClick={()=>send(s.playing?'pause':'start')}>{s.playing?'Pause for all':s.tick===s.last?'Replay for all':'Start for all'}</button>
      <button onClick={()=>send('reset')}>Reset for all</button>
      <select aria-label="Shared speed" value={s.speed} onChange={e=>send('speed',+e.target.value)}>{[1,5,10,20].map(n=><option key={n} value={n}>{n}×</option>)}</select>
     </>}
   </fieldset>}
   {!control&&!s&&<p>Waiting for a controller to load a shift.</p>}
   {s&&<>
    <div className="simstats"><b>{s.frame[0]} / {s.jobs.length} packed</b><b>{s.frame[1]} units</b><b>{s.tick?Math.round(s.frame[0]*3600/s.tick):0} orders/hour</b></div>
    <div className="simmap"><div style={{aspectRatio:s.layout.width+'/'+s.layout.height,minWidth:s.layout.width*35}}>
     {[...s.layout.cells.filter(c=>c.kind!=='Robot'),...s.frame[2].map(([x,y,,mode],i)=>({x,y,kind:mode==='maintenance'?'Offline':'Robot',label:s.codes[i]}))].map((c,i)=>
       <span key={i} title={c.kind+' '+c.label} className={c.kind} style={{width:100/s.layout.width+'%',height:100/s.layout.height+'%',left:100*c.x/s.layout.width+'%',top:100*c.y/s.layout.height+'%'}}>{c.label}</span>)}
    </div></div>
    <div className="scroll"><table><thead><tr><th>Robot</th><th>State</th><th>Battery</th><th>Order</th></tr></thead><tbody>
     {s.frame[2].map(([,,battery,mode,job],i)=><tr key={i}><td>{s.codes[i]}</td><td>{mode}</td><td>{battery}%</td><td>{job===null?'—':'#'+s.jobs[job]}</td></tr>)}
    </tbody></table></div>
   </>}
  </>}
 </section>
}
