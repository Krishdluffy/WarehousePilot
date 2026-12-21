import {useState} from 'react'

const types={robot:'Robot breakdown',aisle:'Block busy aisle',stock:'Shelf stockout',surge:'Order surge',packing:'Packing outage',charging:'Charging outage'}
const names:Record<string,string>={baseline:'No incident',priority:'Priority queue',hungarian:'Hungarian',ortools:'OR-Tools'}
type Kind=keyof typeof types
export type Scenario={kind:Kind,target:string,duration:number,tick:number}
type Score={packed:number,total:number,seconds:number,waits:number,end:string}
export type Recovery={event:Scenario&{until:number|null,extra:number,position:[number,number]|null},winner:string,current:string,scores:Record<string,Score>}
type Props={result?:Recovery,tick:number,disabled:boolean,robots:string[],cells:{kind:string,label:string}[],run:(s:Scenario)=>void}
export function RecoveryPanel({result,tick,disabled,robots,cells,run}:Props){
 const [kind,choose]=useState<Kind>('robot')
 const [target,select]=useState('')
 const [duration,set]=useState(60)
 const options=kind==='robot'?robots:cells.filter(c=>c.kind===(kind==='stock'?'Shelf':kind==='packing'?'Packing':kind==='charging'?'Charging':'')).map(c=>c.label)
 if(result){
  const {event:e,scores,winner,current}=result
  const best=scores[winner],original=scores[current]
  const delay=original.seconds-best.seconds
  return <div className="recovery">
   <h3>{types[e.kind]} · {e.target}</h3>
   <p>At {e.tick}s {e.until!==null?'until '+e.until+'s':' · +'+e.extra+' simulated orders'}. {tick<e.tick?'Upcoming':e.until!==null&&tick>=e.until?'Restored':'Active'}</p>
   <div className="scroll"><table><thead><tr><th>Scenario</th><th>Packed</th><th>Elapsed</th><th>Waits</th></tr></thead>
    <tbody>{Object.entries(scores).map(([key,r])=><tr key={key}>
     <td>{names[key]}{key===current?' (current)':''}{key===winner?' · Selected':''}</td>
     <td title={r.end}>{r.packed}/{r.total}</td><td>{r.seconds}s</td><td>{r.waits}</td>
    </tr>)}</tbody></table></div>
   <p><strong>Replay: {names[winner]}.</strong> {winner===current?'Keeping the current policy.':best.packed>original.packed?(best.packed-original.packed)+' more orders packed.':delay>0?delay+' seconds saved versus the current policy under disruption.':(original.waits-best.waits)+' fewer waits.'} {best.end}.</p>
   <p>Ranked by orders packed, then elapsed time, then waits. Reset from saved data to try another incident.</p>
  </div>
 }
 return <div className="recovery">
  <h3>Disruption & recovery</h3>
  <p>Pause or scrub to the incident time. Compare three dispatch policies and replay the best outcome.</p>
  {kind==='aisle'&&<p>The busiest upcoming open cell is blocked. Robots must route around it.</p>}
  {kind==='stock'&&<p>Unpicked orders for this shelf wait until stock returns.</p>}
  {kind==='surge'&&<p>Adds urgent simulated orders equal to one third of the backlog, up to 20. These orders use negative IDs.</p>}
  <fieldset className="simbar" disabled={disabled}>
   <select aria-label="Disruption" value={kind} onChange={e=>{choose(e.target.value as Kind);select('')}}>
    {Object.entries(types).map(([k,v])=><option key={k} value={k}>{v}</option>)}
   </select>
   {!!options.length&&<select aria-label="Affected location or robot" value={target} onChange={e=>select(e.target.value)}>
    <option value="">Automatic target</option>{options.map(v=><option key={v}>{v}</option>)}
   </select>}
   {kind!=='surge'&&<select aria-label="Outage duration" value={duration} onChange={e=>set(+e.target.value)}>{[15,30,60,120,300].map(v=><option key={v} value={v}>{v}s outage</option>)}</select>}
   <button onClick={()=>run({kind,target,duration,tick})}>Compare recovery at {tick}s</button>
  </fieldset>
 </div>
}
