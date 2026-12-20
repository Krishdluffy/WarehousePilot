import {useState} from 'react'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {request} from './account'

const root='/api/v1/warehouses'
type Facility={id:number,name:string}
type Stock=Facility&{sku:string,shelf:string,available:number,reserved:number}
type Order={id:number,product_id:number,quantity:number,status:string}
type Robot={id:number,code:string,battery:number,status:string}
type Change={path:string,body?:object,form?:HTMLFormElement,method?:string}

async function api<T>(path:string,init?:RequestInit):Promise<T>{
 const response=await request(root+path,init)
 const data=await response.json()
 if(!response.ok)throw Error(data.detail||'Request failed.')
 return data
}
export function Operations(){
 const cache=useQueryClient()
 const [selected,select]=useState(0)
 const [message,notify]=useState('')
 const sites=useQuery({queryKey:['sites'],queryFn:()=>api<Facility[]>('')})
 const id=selected||sites.data?.[0]?.id
 const base='/'+id
 const records=useQuery({queryKey:['records',id],enabled:!!id,queryFn:()=>Promise.all([
   api<Stock[]>(base+'/inventory'),api<Order[]>(base+'/orders'),api<Robot[]>(base+'/robots')
 ])})
 const change=useMutation({
   mutationFn:({path,method='POST',body}:Change)=>api<{id:number}>(path,{
     method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
   }),
   onMutate:()=>notify('Saving…'),
   onError:e=>notify(e.message),
   onSuccess:async(row,{path,form})=>{
     form?.reset()
     if(!path){
       await cache.invalidateQueries({queryKey:['sites']})
       select(row.id)
     }else await cache.invalidateQueries({queryKey:['records',id]})
     notify('Saved.')
   }
 })
 function submit(path:string){
   return (event:React.FormEvent<HTMLFormElement>)=>{
     event.preventDefault()
     const form=event.currentTarget
     const body=Object.fromEntries(Array.from(new FormData(form),([k,v])=>
       [k,['quantity','product_id','battery'].includes(k)?Number(v):v]))
     change.mutate({path,form,body})
   }
 }
 const [items,orders,bots]=records.data??[[],[],[]]
 const code={required:true,maxLength:32,pattern:'[a-zA-Z0-9_\\-]+',title:'Letters, digits, underscores or hyphens'}
 const qty={required:true,type:'number',name:'quantity',min:1,max:1000000,defaultValue:1,'aria-label':'Quantity'}
 return <div className="content ops">
  <div className="heading"><h1>Saved operations</h1><span role="status">{message}</span></div>
  <fieldset disabled={change.isPending}>
   <section><h2>Warehouse</h2>
    <div className="filters">
    {id&&<select aria-label="Current warehouse" value={id} onChange={e=>{select(+e.target.value);notify('')}}>
     {sites.data?.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}
    </select>}
    <form onSubmit={submit('')}><input name="name" required maxLength={80} placeholder="New warehouse name"/><button>Create warehouse</button></form>
    </div>
    <p>Saved to your warehouse account. Demo playback never changes these records.</p>
   </section>
   {(sites.isError||records.isError)&&<button onClick={()=>{sites.refetch();if(id)records.refetch()}}>Could not load records. Retry</button>}
   {(sites.isLoading||records.isLoading)&&<p>Loading records…</p>}
   {records.data&&<div key={id}>
    <section><h2>Products & inventory</h2>
     <form onSubmit={submit(base+'/products')}>
      <input name="sku" placeholder="SKU" {...code}/><input name="name" placeholder="Product name" required maxLength={80}/>
      <input name="shelf" placeholder="Shelf" {...code}/><button>Add product</button>
     </form>
     {!!items.length&&<div className="scroll"><table><thead><tr><th>SKU</th><th>Product</th><th>Shelf</th><th>Available</th><th>Reserved</th><th>Receive stock</th></tr></thead>
      <tbody>{items.map(i=><tr key={i.id}><td>{i.sku}</td><td>{i.name}</td><td>{i.shelf}</td><td>{i.available}</td><td>{i.reserved}</td>
       <td><form onSubmit={submit(base+'/inventory/'+i.id+'/receive')}><input {...qty}/><button>Receive</button></form></td></tr>)}</tbody>
     </table></div>}
    </section>
    <section><h2>Orders</h2>
     {items.some(i=>i.available)?<form onSubmit={submit(base+'/orders')}>
       <select aria-label="Order product" name="product_id">{items.filter(i=>i.available).map(i=><option key={i.id} value={i.id}>{i.sku} · {i.name}</option>)}</select>
       <input {...qty}/><button>Reserve order</button>
     </form>:<p>Receive stock to reserve an order.</p>}
     {!!orders.length&&<div className="scroll"><table><thead><tr><th>Order</th><th>SKU</th><th>Units</th><th>Status</th><th>Actions</th></tr></thead>
      <tbody>{orders.map(o=><tr key={o.id}><td>#{o.id}</td><td>{items.find(i=>i.id===o.product_id)?.sku}</td><td>{o.quantity}</td><td>{o.status}</td>
      <td>{o.status==='reserved'&&<div className="filters">{['Fulfill','Cancel'].map(a=><button key={a} onClick={()=>change.mutate({path:base+'/orders/'+o.id+'/'+a.toLowerCase()})}>{a}</button>)}</div>}</td></tr>)}</tbody>
     </table></div>}
    </section>
    <section><h2>Robot fleet</h2>
     <form onSubmit={submit(base+'/robots')}><input name="code" placeholder="Robot ID" {...code}/>
      Battery % <input type="number" name="battery" aria-label="Battery percentage" required min={0} max={100} defaultValue={100}/><button>Register robot</button>
     </form>
     {bots.map(r=><div className="filters" key={r.id}><b>{r.code}</b>{r.battery}%
      <select aria-label={r.code+' status'} value={r.status} onChange={e=>change.mutate({method:'PATCH',path:base+'/robots/'+r.id,body:{status:e.target.value}})}>
       {['idle','charging','maintenance'].map(state=><option key={state}>{state}</option>)}
      </select></div>)}
    </section>
   </div>}
  </fieldset>
 </div>
}

