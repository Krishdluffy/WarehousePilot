import {useEffect,useRef} from 'react'
import type {Snapshot} from './shift'
const colors=['#6654df','#078774','#d67a17']
type Props={s:Snapshot,selected:string,pick:(id:string)=>void}
export function Floor({s,selected,pick}:Props){
 const plan=useRef<HTMLDivElement>(null)
 useEffect(()=>{
   const view=plan.current
   const current=view?.querySelector('[aria-pressed=true]')
   if(view&&current&&view.scrollWidth>view.clientWidth){
     const target=current.getBoundingClientRect()
     view.scrollLeft+=target.left+target.width/2-view.getBoundingClientRect().left-view.clientWidth/2
   }
 },[selected])
 const cell=[...s.inventory,...s.robots,...s.stations].find(c=>c.id===selected)
 const bot=s.robots.find(r=>r.id===selected)
 const item=s.inventory.find(r=>r.id===selected)
 const x=(n:number)=>n*56-28
 const y=(n:number)=>n*44-14
 const target=(id:string,label:string)=>({
   role:'button',tabIndex:0,'aria-label':label+' '+id,'aria-pressed':id===selected,
   onClick:()=>pick(id),onKeyDown:(e:React.KeyboardEvent)=>{if(['Enter',' '].includes(e.key)){e.preventDefault();pick(id)}}
 })
 return <>
 <div className="plan" ref={plan}>
 <svg viewBox="0 0 728 377" aria-label="Warehouse floor plan">
  <defs><pattern id="dots" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r=".9" fill="#cdd6e2"/></pattern></defs>
  <rect width="728" height="377" fill="url(#dots)"/>
  {['A','B','C'].map((z,i)=><g key={z}>
   <text x="28" y={y(i*2+2)+4} fill="#64748b">{z}</text>
   <path d={'M35 '+y(i*2+3)+'h658'} stroke="#bec9db" strokeDasharray="6 6"/>
  </g>)}
  <text x="364" y="26" fill="#697892" letterSpacing="3">STORAGE</text>
  {s.inventory.map(c=><g key={c.id} transform={`translate(${x(c.x)},${y(c.y)})`} {...target(c.id,'Shelf')}>
    <rect x="-43" y="-25" width="86" height="49" rx="5" fill="#b5c1d2"/>
    <rect x="-43" y="-28" width="86" height="48" rx="5" fill="#e0e6ef" stroke="#aab9cc"/>
    {[0,1,2,3].map(n=><rect key={n} x={-37+n*19} y="-22" width="17" height="17" rx="2" fill={c.units<=10?'#f4bb63':'#a7b7cd'}/>)}
    <text y="11" fill="#374967">{c.id}</text>
  </g>)}
  {s.stations.map(c=><g key={c.id} transform={`translate(${x(c.x)},${y(c.y)})`} {...target(c.id,'Packing')}>
   <rect x="-72" y="-17" width="144" height="34" rx="6" fill="#d0eee6" stroke="#72baa9"/>
   <text y="4" fill="#106452">PACKING · {c.id}</text>
  </g>)}
  {s.robots.map((c,i)=><g key={c.id}>
   <path d={'M'+x(c.x)+' '+y(c.y)+'H'+x(c.to)} stroke={colors[i]} strokeDasharray="5 3" strokeWidth="3"/>
   <g style={{transform:`translate(${x(c.x)}px,${y(c.y)}px)`}} className="moving" {...target(c.id,'Robot')}>
    <rect x="-24" y="-14" width="48" height="28" rx="10" fill={colors[i]} stroke="white" strokeWidth="2"/>
    <text fill="white" y="4">{c.id}</text>
   </g>
  </g>)}
 </svg></div>
 {cell&&<div className="inspect" aria-live="polite"><b>{cell.kind} {cell.id}</b>
 {bot?bot.job?bot.job.id+' → '+bot.job.shelf:'Idle':item?item.product+' · '+item.units+' units':s.orders.filter(o=>o.station===cell.id&&o.status==='Packing').length+' packing'}
 </div>}
 </>
}

