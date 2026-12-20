import {useRef,useState} from 'react'
import {useQuery,useQueryClient} from '@tanstack/react-query'
import {Boxes,Bot,BatteryCharging,PackageCheck,Truck,TrafficCone,Move,Hand,Eraser,Undo2,ZoomIn,ZoomOut} from 'lucide-react'
import {request} from './account'
import './editor.css'

const icons={Shelf:Boxes,Robot:Bot,Charging:BatteryCharging,Packing:PackageCheck,Dispatch:Truck,Obstacle:TrafficCone}
type Kind=keyof typeof icons
type Tool=Kind|'Move'|'Pan'|'Erase'
type Tile={x:number,y:number,kind:Kind,label:string}
type Plan={width:number,height:number,cells:Tile[],version:number}
type Props={site:string,editable:boolean,shelves:string[],robots:string[]}
const tools={Move,Pan:Hand,...icons,Erase:Eraser}
export function Editor({site,editable,shelves,robots}:Props){
 const cache=useQueryClient()
 const key=['layout',site]
 const url=site+'/floor'
 const [history,set]=useState<Plan[]>([])
 const [tool,choose]=useState<Tool>(editable?'Shelf':'Pan')
 const [label,name]=useState('')
 const [selected,pick]=useState<Tile>()
 const [zoom,scale]=useState(50)
 const [notice,say]=useState('')
 const [busy,lock]=useState(false)
 const pan=useRef<number[]|undefined>(undefined)
 const {data,error,refetch}=useQuery<Plan>({queryKey:key,queryFn:async()=>{
   const r=await request('/api/v1/warehouses'+url)
   if(!r.ok)throw Error()
   return r.json()
 }})
 if(error)return <button onClick={()=>refetch()}>Retry loading floor</button>
 if(!data)return <p>Loading floor…</p>
 const plan=history.at(-1)??data
 const {width,height,cells}=plan
 const index=new Map(cells.map(c=>[c.y*width+c.x,c]))
 const dirty=history.length>0
 function change(next:Plan){
   if(!editable||busy)return
   if(next.cells.some(c=>c.x>=next.width||c.y>=next.height))return say('Move or erase items outside the new boundary first.')
   set([...history.slice(-59),next]);pick(undefined);say('')
 }
 function place(x:number,y:number,drag?:Tile){
   const hit=index.get(y*width+x)
   if(!editable||busy||tool==='Pan')return
   if(!drag&&tool==='Erase'){if(hit)change({...plan,cells:cells.filter(c=>c!==hit)});return}
   if(hit&&!drag){pick(hit);choose('Move');say('Choose an empty cell to move '+hit.label);return}
   if(hit)return say('Cell occupied.')
   const moving=drag??(tool==='Move'?selected:undefined)
   if(moving){change({...plan,cells:cells.map(c=>c===moving?{...c,x,y}:c)});return}
   if(tool==='Move'||tool==='Erase')return say('Select an item first.')
   const used=new Set(cells.filter(c=>c.kind===tool).map(c=>c.label.toUpperCase()))
   let n=1
   while(used.has(tool[0]+n))n++
   const id=label.trim().toUpperCase()||tool[0]+n
   if(!/^[A-Z0-9_-]{1,32}$/.test(id)||used.has(id))return say('Use a unique label with letters, digits, hyphens or underscores.')
   change({...plan,cells:[...cells,{x,y,kind:tool,label:id}]});name('')
 }
 async function save(){
   lock(true)
   try{
    const r=await request('/api/v1/warehouses'+url,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(plan)})
    const result=await r.json()
    if(!r.ok){say(result.detail||'Save failed.');return}
    cache.setQueryData(key,result);set([]);say('Floor saved.');pick(undefined)
   }catch{say('Connection interrupted. Reload to check the saved version.')}finally{lock(false)}
 }
 const options=tool==='Shelf'?shelves:tool==='Robot'?robots:[]
 return <section className="editor">
  <h2>Floor layout <small>{dirty?'Unsaved changes':'Version '+data.version} · {cells.length} items</small></h2>
  <div className="palette">{(Object.keys(tools) as Tool[]).filter(t=>editable||t==='Pan').map(t=>{
   const Icon=tools[t]
   return <button key={t} aria-pressed={tool===t} onClick={()=>{choose(t);pick(undefined);name('');say('')}}><Icon/>{t}</button>
  })}</div>
  <div className="palette">
   {(['width','height'] as const).map(k=><label key={k}>{k} <select disabled={!editable||busy} value={plan[k]} onChange={e=>change({...plan,[k]:+e.target.value})}>{Array.from({length:37},(_,i)=><option key={i}>{4+i}</option>)}</select></label>)}
   {tool in icons&&<><input aria-label="Item label" placeholder="Label (auto)" list="codes" value={label} maxLength={32} onChange={e=>name(e.target.value)}/><datalist id="codes">{Array.from(new Set(options)).map(v=><option key={v}>{v}</option>)}</datalist></>}
   <button aria-label="Zoom out" disabled={zoom<=32} onClick={()=>scale(zoom-6)}><ZoomOut/></button>
   <button aria-label="Zoom in" disabled={zoom>=92} onClick={()=>scale(zoom+6)}><ZoomIn/></button>
  </div>
  <div className={'canvas '+(tool==='Pan'?'panning':'')} onPointerDown={e=>{
    if(tool!=='Pan')return
    const el=e.currentTarget;el.setPointerCapture(e.pointerId);pan.current=[e.clientX+el.scrollLeft,e.clientY+el.scrollTop]
  }} onPointerMove={e=>{if(pan.current)e.currentTarget.scrollTo(pan.current[0]-e.clientX,pan.current[1]-e.clientY)}} onLostPointerCapture={()=>pan.current=undefined}>
   <div style={{display:'grid',gridTemplateColumns:'repeat('+width+', '+zoom+'px)',width:'max-content'}}>
   {Array.from({length:width*height},(_,i)=>{
    const x=i%width,y=Math.floor(i/width),c=index.get(i),Icon=c&&icons[c.kind]
    const title=(c?c.kind+' '+c.label:'Empty')+' · '+(x+1)+', '+(y+1)
    return <button key={i} style={{height:zoom}} className={c?.kind} title={title} aria-label={title} aria-pressed={!!c&&selected===c}
      draggable={!!c&&editable&&tool!=='Pan'} onDragStart={e=>e.dataTransfer.setData('application/x-warehouse',String(i))}
      onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();const id=e.dataTransfer.getData('application/x-warehouse');const from=id&&index.get(+id);if(from)place(x,y,from)}}
      onClick={()=>place(x,y)}>{Icon&&<Icon/>}<span>{c?.label}</span></button>
   })}
   </div>
  </div>
  <p role="status">{notice||(editable?'Choose a tool and tap an empty cell. Drag an item or tap it and its destination. Save before leaving.':'Read only · Drag to pan.')}</p>
  {editable&&<div className="palette">
    <button disabled={!dirty||busy} onClick={()=>{set(history.slice(0,-1));pick(undefined);say('')}}><Undo2/>Undo</button>
    <button disabled={busy} onClick={()=>{if(!dirty||confirm('Discard unsaved edits?')){set([]);pick(undefined);say('');refetch()}}}>Reload</button>
    <button className="commit" disabled={busy||!dirty} onClick={save}>{busy?'Saving…':'Save floor'}</button>
  </div>}
 </section>
}
