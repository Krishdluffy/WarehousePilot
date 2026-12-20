/// <reference types='vite/client' />
import notices from './MAP-LICENSES.txt?raw'
import {useEffect,useRef,useState} from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import {feature} from 'topojson-client'
import atlas from 'world-atlas/countries-110m.json'
import type {Topology,GeometryCollection} from 'topojson-specification'
import {useQuery} from '@tanstack/react-query'
import {LocateFixed,Play,Pause,Ship} from 'lucide-react'
import {request} from './account'
import {Details} from './details'
import {path,port,ports,type Point} from './ports'
import './tracking.css'

const world=feature(atlas as unknown as Topology,atlas.objects.countries as unknown as GeometryCollection)
type Row={id:number,origin:string,destination:string,status:string,eta:string}
type Event=Row & {action:string,recorded_at:string}
const demo={id:0,origin:'Mumbai',destination:'Dubai',status:'in_transit',eta:''}
const ref=(r:Row)=>r.id?'SHP-'+String(r.id).padStart(4,'0'):'DEMO'
const miles=(a:Point,b:Point)=>L.latLng(a).distanceTo(b)/1852
function position(points:Point[],fraction:number):Point{
 const lengths=points.slice(1).map((p,i)=>miles(points[i],p))
 let left=fraction*lengths.reduce((a,b)=>a+b,0)
 for(const [i,d] of lengths.entries()){
  if(left<=d&&d>0){
   const [a,b]=points[i], [c,e]=points[i+1]
   return [a+(c-a)*left/d,b+(e-b)*left/d]
  }
  left-=d
 }
 return points[points.length-1]
}

export function RouteMap({a,b,progress,stops}:{a:string,b:string,progress?:number,stops?:string[]}){
 const container=useRef<HTMLDivElement>(null)
 const marker=useRef<L.Marker|null>(null)
 const fit=useRef(()=>{})
 useEffect(()=>{
  const map=L.map(container.current!,{preferCanvas:true,minZoom:1,maxZoom:8,zoomSnap:0.25,scrollWheelZoom:false,attributionControl:false})
  const line=stops?stops.map(n=>ports[n]):path(a,b)
  for(const offset of [-360,0,360]){
   if(offset!==0&&!line.some(p=>Math.abs(p[1])>180&&p[1]*offset>0))continue
   L.geoJSON(world,{interactive:false,coordsToLatLng:c=>L.latLng(c[1],c[0]+offset),style:{weight:1,color:'#91b9bb',fillColor:'#f5f5e9',fillOpacity:1}}).addTo(map)
  }
  const bounds=L.latLngBounds(line)
  fit.current=()=>map.fitBounds(bounds,{padding:[46,54],maxZoom:7,animate:false})
  fit.current()
  L.polyline(line,{color:'#fff',weight:7,interactive:false}).addTo(map)
  L.polyline(line,{color:'#097c77',weight:3,dashArray:'7 6'}).addTo(map)
  stops?.slice(1,-1).forEach((n,i)=>{
   L.circleMarker(ports[n],{radius:7,color:'white',weight:2,fillColor:'#08796c',fillOpacity:1})
    .bindTooltip(n,{permanent:true,direction:i%2?'bottom':'top',offset:[0,i%2?8:-8]}).addTo(map)
  })
  for(const [i,name] of [a,b].entries()){
   const p=line[i?line.length-1:0]
   L.circleMarker(p,{radius:8,weight:3,color:'#fff',fillColor:i?'#dc6028':'#123654',fillOpacity:1})
    .bindTooltip(name,{permanent:true,direction:i?'top':'bottom',offset:[0,i?-9:9]})
    .bindPopup((i?'Destination · ':'Origin · ')+name+' · '+ports[name].join(', ')).addTo(map)
  }
  if(progress!==undefined)marker.current=L.marker(line[0],{title:'Simulated position',icon:L.divIcon({className:'vessel',iconSize:[26,26],html:'◆'})}).addTo(map)
  const resize=new ResizeObserver(()=>{map.invalidateSize();fit.current()})
  resize.observe(container.current!)
  return ()=>{resize.disconnect();map.remove();marker.current=null}
 },[a,b,progress!==undefined,stops])
 useEffect(()=>{if(progress!==undefined)marker.current?.setLatLng(position(path(a,b),progress/100))},[progress,a,b])
 return <div className="sea"><div ref={container} aria-label={a+' to '+b+' interactive map'}/>
 <button title="Fit route" aria-label="Fit route" onClick={()=>fit.current()}><LocateFixed/></button>
 <small>Leaflet · Natural Earth</small></div>
}

function Timeline({id}:{id:number}){
 const events=useQuery<Event[]>({queryKey:['history',id],refetchInterval:60000,queryFn:async()=>{
 const res=await request('/api/v1/shipments/'+id+'/history')
 if(!res.ok)throw Error()
 return res.json()
 }})
 return <div className="timeline"><h2>Recorded updates</h2>
 {events.isError?'Could not load history':events.isPending?'Loading…':events.data.slice().reverse().map(e=><div key={e.id}>
 <b>{e.action} · {e.status.replace('_',' ')}</b><p>{e.origin} → {e.destination} · ETA {e.eta}</p>
 <small>{new Date(e.recorded_at).toLocaleString()}</small></div>)}</div>
}

export function Tracking({rows,initial}:{rows:Row[],initial?:number}){
 const [selected,select]=useState(initial??rows[0]?.id??0)
 const [progress,seek]=useState(35)
 const [playing,play]=useState(false)
 const r=rows.find(s=>s.id===selected)??rows[0]??demo
 const active=selected===0?demo:r
 const a=port(active.origin),b=port(active.destination)
 const sample=!active.id
 useEffect(()=>{
   if(!playing||!sample||progress>=100)return
   const timer=setTimeout(()=>seek(x=>Math.min(100,x+1)),150)
   return ()=>clearTimeout(timer)
 },[playing,progress,sample])
 return <section className="panel tracking">
 <div className="row tools"><h2>{sample?'Demo voyage':'Shipment route'}</h2>
 <select aria-label="Select shipment" value={active.id} onChange={e=>{play(false);select(+e.target.value)}}>
 {[...rows,demo].map(x=><option key={x.id} value={x.id}>{ref(x)} · {x.origin} → {x.destination}</option>)}</select></div>
 <div className="mapgrid"><div>
 {a&&b&&a!==b?<RouteMap a={a} b={b} progress={sample?progress:undefined}/>:<div className="unknown"><h2>Route unavailable</h2><p>{a===b&&a?'Both names point to the same port.':'Unrecognized port · '+[!a&&active.origin,!b&&active.destination].filter(Boolean).join(', ')}</p><p>Use Manage to edit the ports.</p></div>}
 {sample?<div className="player"><button onClick={()=>{if(progress===100){seek(0);play(true)}else play(!playing)}}>{playing&&progress<100?<Pause/>:<Play/>}{progress===100?'Replay':playing?'Pause':'Play'}</button>
 <input aria-label="Simulated voyage progress" type="range" min="0" max="100" value={progress} onChange={e=>{play(false);seek(+e.target.value)}}/><b>{progress}%</b></div>:null}
 <p className="mt-3">{sample?'Simulation only. Drag the slider to explore a sample voyage.':'Illustrative port connection only. No live vessel position or navigable course.'}</p>
 </div><div className="voyage"><div className="row"><strong>{ref(active)}</strong>{sample?<Ship/>:<Details row={active}/>}</div>
 <small>ORIGIN</small><h2>{active.origin}</h2><small>DESTINATION</small><h2>{active.destination}</h2>
 {a&&b&&a!==b&&<p>{Math.round(miles(ports[a],ports[b])).toLocaleString()} nautical miles · direct distance</p>}
 {sample?<><small>SIMULATED STAGE</small><h2>{progress===0?'At origin':progress===100?'Arrived':progress<82?'Arabian Sea':'Approaching Dubai'}</h2></>:<>
 <small>MANUAL STATUS</small><h2 className="capitalize">{active.status.replace('_',' ')}</h2><p>ETA {active.eta}</p><Timeline id={active.id}/></>}
 </div></div>
 <details><summary>Supported ports ({Object.keys(ports).length})</summary><p>{Object.keys(ports).sort().join(' · ')}</p></details><details><summary>Map credits</summary><pre className="whitespace-pre-wrap text-xs">{notices}</pre></details></section>
}

export function Preview({back}:{back:()=>void}){
 return <div className="preview"><div className="row intro"><h1>FreightPilot</h1><button onClick={back}>Back to sign in →</button></div><Tracking rows={[]}/></div>
}


