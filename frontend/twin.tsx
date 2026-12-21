import {useEffect,useState} from 'react'
import {request} from './account'
import './twin.css'

type Edit={x:number,y:number,kind:string}
type Cell=Edit&{label:string}
type Layout={width:number,height:number,cells:Cell[]}
type Snapshot={snapshot:string,layout:Layout,robots:{code:string}[],orders:number}
type Replay={layout:Layout,codes:string[],allocation:string,frames:[number,[number,number][]][],
 packed:number,total:number,seconds:number,waits:number,end:string}
type Candidate={change:string,robots:number,allocation:string,edits:Edit[],packed:number,total:number,
 seconds:number,waits:number,current:boolean,end:string}
type Ranking={rows:Candidate[],reason:string,finished:boolean}
type Pair={baseline:Replay,trial:Replay}
const same=(a:Edit,b:Edit)=>a.x===b.x&&a.y===b.y
const kinds=['Robot','Packing','Charging','Obstacle','Remove']
const symbols:Record<string,string>={Robot:'R',Packing:'P',Charging:'C',Obstacle:'#',Remove:'×',Shelf:'S',Dispatch:'D'}

function Board({layout,edits=[],edit,replay,tick=0}:{layout:Layout,edits?:Edit[],edit?:(p:Edit)=>void,replay?:Replay,tick?:number}){
 const {width,height,cells}=layout
 const locations=new Map(cells.map(c=>[c.y*width+c.x,c]))
 const frame=replay?.frames[Math.min(tick,replay.seconds)]
 return <div className="simmap"><div style={{aspectRatio:width+'/'+height,minWidth:width*(edit?28:21)}}>
  {Array.from({length:width*height},(_,i)=>{
   const x=i%width,y=Math.floor(i/width),base=locations.get(i)
   const change=edits.find(e=>e.x===x&&e.y===y)
   const kind=change?.kind??base?.kind??''
   const style={left:x*100/width+'%',top:y*100/height+'%',width:100/width+'%',height:100/height+'%'}
   const title=(kind||'Empty')+' '+(base?.label??'')+' ('+x+', '+y+')'
   if(edit)return <button type="button" key={i} title={title} aria-label={title} aria-pressed={!!change}
    className={'tile '+kind} style={style} onClick={()=>edit({x,y,kind:base?.kind??''})}>{symbols[kind]}</button>
   if(!base||kind==='Robot')return null
   return <span title={title} key={i} className={kind} style={style}>{symbols[kind]}</span>
  })}
  {frame?.[1].map(([x,y],i)=><span key={'r'+i} className="Robot" title={replay?.codes[i]}
   style={{left:x*100/width+'%',top:y*100/height+'%',width:100/width+'%',height:100/height+'%'}}>{i+1}</span>)}
 </div></div>
}

function Results({pair}:{pair:Pair}){
 const [tick,seek]=useState(0)
 const [playing,play]=useState(false)
 const {baseline:a,trial:b}=pair
 const end=Math.max(a.seconds,b.seconds)
 const complete=a.packed===a.total&&b.packed===b.total
 const diff=b.seconds-a.seconds
 useEffect(()=>{
  if(!playing)return
  if(tick>=end){play(false);return}
  const timer=setTimeout(()=>seek(t=>t+1),80)
  return ()=>clearTimeout(timer)
 },[playing,tick,end])
 return <>
  <h3>Shift comparison</h3>
  <p>{!complete?'At least one shift stopped with unfinished orders. Compare completion counts before elapsed time.':
   a.total!==b.total?'Order counts differ. Compare orders per minute across completed shifts.':
   diff===0?'Both shifts finished in the same time.':'The scenario finished '+Math.abs(diff)+' seconds '+(diff<0?'earlier.':'later.')}</p>
  <div className="simbar">
   <button onClick={()=>{if(tick===end)seek(0);play(!playing)}}>{playing?'Pause replay':'Play both shifts'}</button>
   <button onClick={()=>{play(false);seek(0)}}>Rewind</button>
   <b>{tick} / {end} seconds</b>
  </div>
  <input type="range" aria-label="Twin playback" min={0} max={end} value={tick} onChange={e=>{play(false);seek(Number(e.target.value))}}/>
  <div className="twins">{[a,b].map((r,i)=><div key={i}>
   <h3>{i?'Scenario':'Saved baseline'} · {r.codes.length} robots · {r.allocation}</h3>
   <p>{r.frames[Math.min(tick,r.seconds)][0]} / {r.total} packed at {Math.min(tick,r.seconds)}s</p>
   <Board layout={r.layout} replay={r} tick={tick}/>
   <strong>Final: {r.packed}/{r.total} packed in {r.seconds}s</strong>
   <p>{r.end} · {r.waits} waits {r.seconds>0&&r.total===r.packed&&' · '+(60*r.packed/r.seconds).toFixed(1)+' orders/min'}</p>
  </div>)}</div>
 </>
}

export function Twin({site}:{site:string}){
 const [source,load]=useState<Snapshot>()
 const [edits,setEdits]=useState<Edit[]>([])
 const [tool,choose]=useState('Robot')
 const [demand,scale]=useState(100)
 const [allocation,assign]=useState('priority')
 const [pair,setPair]=useState<Pair>()
 const [ranking,rank]=useState<Ranking>()
 const [goal,setGoal]=useState('fastest')
 function show(value?:Pair){setPair(value);rank(undefined)}
 const [busy,lock]=useState(false)
 const [error,warn]=useState('')
 function reset(){setEdits([]);scale(100);assign('priority');show(undefined);warn('')}
 async function run(compare:boolean,optimize=false){
  lock(true);warn('');show(undefined)
  try{
   const response=await request('/api/v1/warehouses'+site+'/twin'+(optimize?'/optimize':''),compare?{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({snapshot:source?.snapshot,edits,demand,allocation,goal:optimize?goal:undefined})
   }:undefined)
   const data=await response.json()
   if(!response.ok){warn(data.detail||'Unable to run the twin.');return}
   if(optimize)rank(data)
   else if(compare)show(data)
   else{reset();load(data)}
  }catch{warn('Twin unavailable. Please retry.')}finally{lock(false)}
 }
 function edit(p:Edit){
  warn('')
  if(edits.some(e=>same(e,p))){setEdits(edits.filter(e=>!same(e,p)));show(undefined);return}
  if(edits.length>=16){warn('Undo an edit before adding more.');return}
  if(tool==='Remove'?!kinds.includes(p.kind):!!p.kind){warn(tool==='Remove'?'Select an existing robot, station or obstacle.':'Choose an empty tile.');return}
  setEdits([...edits,{...p,kind:tool}]);show(undefined)
 }
 const count=Math.round((source?.orders??0)*demand/100)
 return <section className="sim twin" aria-label="Digital twin">
  <h2>Digital twin &amp; what-if analysis <button disabled={busy} onClick={()=>run(false)}>{source?'Reload twin':'Load twin'}</button></h2>
  <p>Compare a copy of your saved floor, fleet and reserved orders with a proposed shift. Edits stay in this tab. Reloading discards the scenario.</p>
  {source&&<fieldset disabled={busy} style={{minWidth:0,border:0,padding:0}}>
   <div className="simbar">
    <strong>Baseline · {source.robots.length} robots · {source.orders} orders · priority queue</strong>
    <label>Scenario demand <select value={demand} onChange={e=>{scale(Number(e.target.value));show(undefined);warn('')}}>
     {[50,75,100,125,150,175,200].map(n=><option key={n} value={n} disabled={Math.round(source.orders*n/100)>150}>{n}%</option>)}
    </select></label>
    <label>Scenario allocation <select value={allocation} onChange={e=>{assign(e.target.value);show(undefined)}}>
     <option value="priority">Priority queue</option><option value="hungarian">Hungarian</option><option value="ortools">OR-Tools</option>
    </select></label>
   </div>
   <p>Scenario: {count} orders sampled or repeated from the saved queue, up to 150. Both shifts use cooperative A*.</p>
   <div className="simbar">
    <label>Floor tool <select value={tool} onChange={e=>{choose(e.target.value);warn('')}}>{kinds.map(k=><option key={k} value={k}>{k==='Remove'?k:'Add '+k}</option>)}</select></label>
    <span>{edits.length}/16 edits</span>
   </div>
   <p>Select an empty tile to add an object. Use Remove on a robot, station or obstacle. Select a highlighted tile to undo. New robots start fully charged.</p>
   <Board layout={source.layout} edits={edits} edit={edit}/>
   <p>R Robot · S Shelf · P Packing · C Charging · D Dispatch · # Obstacle · × Removed</p>
   <div className="simbar">
    <button onClick={()=>run(true)}>{busy?'Calculating...':'Compare shifts'}</button>
    <button onClick={reset}>Reset scenario</button>
   </div>
   <h3>Scenario optimizer</h3>
   <p>Test the current fleet and, where feasible, one fewer or one more robot with each allocation method. All runs use your scenario demand and floor edits.</p>
   <div className="simbar">
    <label>Optimization goal <select value={goal} onChange={e=>{setGoal(e.target.value);rank(undefined)}}>
     <option value="fastest">Fastest shift</option><option value="lean">Lean fleet (within 10% of fastest)</option>
    </select></label>
    <button onClick={()=>run(true,true)}>Optimize scenarios</button>
   </div>
   {ranking&&<div aria-live="polite">
    <strong>{ranking.finished?'Recommended: '+ranking.rows[0].robots+' robots with '+ranking.rows[0].allocation:'No completed shift'}</strong>
    <p>{ranking.reason} Tested {ranking.rows.length} configurations. Loading one changes only the draft. Select Compare shifts to replay.</p>
    <div className="scroll"><table><thead><tr>
     <th>Rank</th><th>Fleet change</th><th>Robots</th><th>Allocation</th><th>Packed</th><th>Time</th><th>Orders/min</th><th>Waits</th><th>Draft</th>
    </tr></thead><tbody>{ranking.rows.map((r,i)=><tr key={i}>
     <td>{i+1}</td><td>{r.change}</td><td>{r.robots}</td><td>{r.allocation}</td>
     <td>{r.packed}/{r.total}{r.packed<r.total&&' - '+r.end}</td><td>{r.seconds}s</td>
     <td>{r.packed===r.total&&r.seconds?(60*r.packed/r.seconds).toFixed(1):'-'}</td><td>{r.waits}</td>
     <td>{r.current?'Current':<button aria-label={'Load rank '+(i+1)} onClick={()=>{
      setEdits(r.edits);assign(r.allocation);show(undefined);warn('')
     }}>Load</button>}</td>
    </tr>)}</tbody></table></div>
   </div>}
  </fieldset>}
  {error&&<p role="alert">{error}</p>}
  {pair&&<Results pair={pair}/>}
 </section>
}
