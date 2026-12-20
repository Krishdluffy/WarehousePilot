import {request} from './account'
import * as Dialog from '@radix-ui/react-dialog'
import {useState} from 'react'
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query'
import {Button} from './button'

type Entry={id:number,origin:string,destination:string,eta:string,status:string}
type Snapshot=Entry & {recorded_at:string,action:string}
export function Details({row}:{row:Entry}){
 const [open,setOpen]=useState(false)
 const [confirm,setConfirm]=useState(false)
 const client=useQueryClient()
 const url='/api/v1/shipments/'+row.id
 const history=useQuery<Snapshot[]>({queryKey:['history',row.id],enabled:open,queryFn:async()=>{
   const res=await request(url+'/history')
   if(!res.ok)throw Error()
   return res.json()
 }})
 const update=useMutation({
   mutationFn:async(data:FormData|null)=>{
     const res=await request(url,data?{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(data))}:{method:'DELETE'})
     if(!res.ok)throw Error(res.status===422?'Check the ports and date.':'Refresh the register and try again.')
   },
   onSuccess:()=>{
     setOpen(false)
     client.invalidateQueries({queryKey:['shipments']})
     client.invalidateQueries({queryKey:['history',row.id]})
   }
 })
 return <Dialog.Root open={open} onOpenChange={v=>{if(!update.isPending){setOpen(v);setConfirm(false);update.reset()}}}>
 <Dialog.Trigger className="underline font-semibold cursor-pointer">Manage</Dialog.Trigger>
 <Dialog.Portal><Dialog.Overlay className="fixed inset-0 bg-slate-950/55"/>
 <Dialog.Content className="panel modal">
 <div className="row"><Dialog.Title>Shipment #{row.id}</Dialog.Title><Dialog.Close>Close</Dialog.Close></div>
 <Dialog.Description>{row.origin} → {row.destination}</Dialog.Description>
 {update.isError&&<p role="alert">{update.error.message}</p>}
 {confirm?<><p className="my-4">Archive this shipment? It will leave the register. Its history stays accessible through the API.</p>
 <div className="row"><button onClick={()=>setConfirm(false)}>Cancel</button><Button disabled={update.isPending} onClick={()=>update.mutate(null)}>Confirm archive</Button></div></>:
 <form onSubmit={e=>{e.preventDefault();update.mutate(new FormData(e.currentTarget))}}>
 {(['origin','destination','eta'] as const).map(k=><label key={k}>{k==='eta'?'Expected arrival':k==='origin'?'Origin':'Destination'}
 <input required minLength={2} maxLength={80} name={k} type={k==='eta'?'date':'text'} defaultValue={row[k]}/></label>)}
 <label>Status <select name="status" defaultValue={row.status}>{['booked','in_transit','delayed','delivered'].map(s=><option value={s} key={s}>{s.replace('_',' ')}</option>)}</select></label>
 <div className="row"><button type="button" onClick={()=>setConfirm(true)}>Archive</button><Button disabled={update.isPending}>Save changes</Button></div></form>}
 <h2 className="mt-5">Shipment history</h2>
 {history.isError?'Could not load history.':history.data?.map(e=><div className="border-t py-2" key={e.id}>
 <b>{e.action} · {e.status.replace('_',' ')}</b>
 <p>{e.origin} → {e.destination} · ETA {e.eta}</p><small>{new Date(e.recorded_at).toLocaleString()}</small></div>)}
 </Dialog.Content></Dialog.Portal></Dialog.Root>
}

