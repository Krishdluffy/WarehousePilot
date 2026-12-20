import {createRoot} from 'react-dom/client'
import {useState} from 'react'
import {QueryClient, QueryClientProvider, useQuery} from '@tanstack/react-query'
import {Warehouse, Bot, Boxes, PackageCheck} from 'lucide-react'
import {Account, Identity, request} from './account'
import './style.css'

type Cell = {id:string, kind:'Shelf'|'Robot'|'Packing', x:number, y:number, battery?:number}
const icons = {Shelf:Boxes, Robot:Bot, Packing:PackageCheck}
const client = new QueryClient()

function Floor(){
 const [id, select] = useState('R01')
 const {data,isError,refetch} = useQuery<{name:string,cells:Cell[]}>({
   queryKey:['floor'], queryFn:async()=>{
     const res=await request('/api/v1/warehouses/preview')
     if(!res.ok)throw Error()
     return res.json()
   }
 })
 if(isError)return <button onClick={()=>refetch()}>Floor unavailable. Retry</button>
 if(!data)return <p>Loading floor?</p>
 const selected=data.cells.find(c=>c.id===id)
 return <>
   <div className="mt-10 mb-5"><small>FACILITY 01 / STATIC PREVIEW</small>
   <h1>{data.name}</h1><p>Select a shelf, robot or packing station to inspect its position.</p></div>
   <div className="overflow-auto rounded-2xl">
    <div className="floor">
    {data.cells.map(c=>{
      const Icon=icons[c.kind]
      return <button key={c.id} aria-label={c.kind+' '+c.id} aria-pressed={id===c.id}
        className={c.kind} style={{gridRow:c.y,gridColumn:c.x}} onClick={()=>select(c.id)}>
        <Icon/>{c.id}</button>
    })}
    </div>
   </div>
   {selected&&<div aria-live="polite" className="mt-4 rounded-xl bg-white border border-slate-200 p-5 flex flex-wrap gap-5">
     <strong>{selected.kind} {selected.id}</strong>
     <span>Column {selected.x} ? Row {selected.y}</span>
     {selected.battery!==undefined&&<span>Battery {selected.battery}%</span>}
   </div>}
 </>
}

createRoot(document.getElementById('root')!).render(
 <QueryClientProvider client={client}><Account>{(user,exit)=>
   <div className="max-w-6xl mx-auto p-5">
    <div className="flex justify-between items-center gap-4 flex-wrap">
     <strong className="flex items-center gap-2 text-xl"><Warehouse/>WarehousePilot</strong>
     <Identity user={user} exit={exit}/>
    </div>
    <Floor/>
   </div>
 }</Account></QueryClientProvider>)
