import {Predictions} from './predictions'
import {Twin} from './twin'
import {Jobs} from './jobs'
import {LiveShift} from './live'
import {Simulator} from './simulator'
import {Editor} from './editor'
import {useState} from 'react'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {request} from './account'

const root='/api/v1/warehouses'
type Facility={id:number,name:string,role:string}
type Stock=Facility&{sku:string,shelf:string,available:number,reserved:number}
type Order={sample?:{customer:string,priority:string,minute:number},id:number,product_id:number,quantity:number,status:string}
type Robot={id:number,code:string,battery:number,status:string}
type Change={path:string,body?:object,form?:HTMLFormElement,method?:string}

async function api<T>(path:string,init?:RequestInit):Promise<T>{
 const response=await request(root+path,init)
 const data=await response.json()
 if(!response.ok)throw Error(data.detail||'Request failed.')
 return data
}
const tools=['Overview','AI assistant','Digital twin','Forecasts','Simulator','Live shift','Jobs','Floor editor','Stock','Orders','Robots','Setup']
export function Operations({account,email,tool,setTool,openDemo}:{account:number,email:string,tool:string,setTool:(name:string)=>void,openDemo:()=>void}){
 const cache=useQueryClient()
 const selectionKey='warehousepilot-warehouse-'+account
 const [selected,setSelected]=useState(()=>{
   try{return Number(localStorage.getItem(selectionKey))||0}catch{return 0}
 })
 function select(id:number){
   setSelected(id)
   try{localStorage.setItem(selectionKey,String(id))}catch{}
 }
 const [message,notify]=useState('')
 const sites=useQuery({queryKey:['sites'],queryFn:()=>api<Facility[]>('')})
 const site=sites.data?.find(w=>w.id===selected)??sites.data?.[0]
 const id=site?.id
 const admin=site?.role==='administrator'
 const manage=admin||site?.role==='manager'
 const operate=manage||site?.role==='operator'
 const base='/'+id
 const records=useQuery({queryKey:['records',id],enabled:!!id,queryFn:()=>Promise.all([
   api<Stock[]>(base+'/inventory'),api<Order[]>(base+'/orders'),api<Robot[]>(base+'/robots')
 ])})
 const team=useQuery({queryKey:['members',id],enabled:admin,queryFn:()=>api<{id:number,email:string,role:string}[]>(base+'/members')})
 const change=useMutation({
   mutationFn:({path,method='POST',body}:Change)=>api<{id:number}>(path,{
     method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
   }),
   onMutate:()=>notify('Saving…'),
   onError:e=>{notify(e.message);cache.invalidateQueries({queryKey:['sites']})},
   onSuccess:async(row,{path,form})=>{
     if(path!=='/generate')form?.reset()
     if(!path||path==='/generate'){
       await cache.invalidateQueries({queryKey:['sites']})
       select(row.id)
       if(tool==='Setup')setTool('Overview')
     }else await cache.invalidateQueries({queryKey:['records',id]})
     if(path.includes('/members'))await cache.invalidateQueries({queryKey:['members',id]})
     notify('Saved.')
   }
 })
 function submit(path:string){
   return (event:React.FormEvent<HTMLFormElement>)=>{
     event.preventDefault()
     const form=event.currentTarget
     const body=Object.fromEntries(Array.from(new FormData(form),([k,v])=>
       [k,['quantity','product_id','battery','account','seed'].includes(k)?Number(v):v]))
     change.mutate({path,form,body,method:path.endsWith('/members')?'PUT':'POST'})
   }
 }
 const [items,orders,bots]=records.data??[[],[],[]]
 const code={required:true,maxLength:32,pattern:'[a-zA-Z0-9_\\-]+',title:'Letters, digits, underscores or hyphens'}
 const qty={required:true,type:'number',name:'quantity',min:1,max:1000000,defaultValue:1,'aria-label':'Quantity'}
 const active=id?tool:'Setup'
 return <div className="content ops">
  <div className="heading"><h1>{active==='Overview'&&site?site.name:tool==='AI assistant'?'AI assistant':'Saved operations'}</h1><span role="status">{message}</span></div>
  <fieldset disabled={change.isPending}>
   <div className="siteStrip">
    {id&&<select aria-label="Current warehouse" value={id} onChange={e=>{select(+e.target.value);notify('')}}>
     {sites.data?.map(w=><option key={w.id} value={w.id}>{w.name} #{w.id} ({w.role})</option>)}
    </select>}
    {id?<div className="counts"><b>{items.length} SKUs</b><b>{orders.length} orders</b><b>{bots.length} robots</b></div>:<p>{sites.isLoading?'Checking warehouses...':'Generate a sample warehouse or create an empty one to start using '+(tool==='Setup'?'saved operations':tool)+'.'}</p>}
   </div>
   {id&&<div className="toolPicker" aria-label="Warehouse tools">
    {tools.map(name=><button type="button" key={name} aria-pressed={name===active} onClick={()=>setTool(name)}>{name}</button>)}
    <select value={active} aria-label="Warehouse tool" onChange={e=>setTool(e.target.value)}>{tools.map(name=><option key={name}>{name}</option>)}</select>
   </div>}
   {!id&&sites.isSuccess&&<section className="welcome24">
    <h2>{tool==='AI assistant'?'Choose a warehouse to use the AI assistant':'Set up your first warehouse'}</h2>
    <p>Generate sample data to try the tools right away, or create an empty warehouse using the form below.</p>
    <button type="button" onClick={openDemo}>Explore the three-robot demo</button>
   </section>}
   <div hidden={active!=='Setup'||(!id&&!sites.isSuccess)}>
   <section><h2>Sample warehouse</h2>
    <p>Creates a separate 16 by 12 floor with 30 products, 5 robots and reserved orders. Save any open floor edits before switching.</p>
    <form onSubmit={submit('/generate')}>
     <select name="scenario" aria-label="Scenario">
      <option value="Normal">Normal shift - 30 orders</option>
      <option value="Surge">Demand surge - 90 orders</option>
      <option value="Breakdown">Robot breakdown - 30 orders</option>
     </select>
     <label>Seed <input name="seed" type="number" required min={0} max={999999} defaultValue={42}/></label>
     <button>Generate sample warehouse</button>
    </form>
    <p>Repeat a seed and scenario to reproduce the dataset. Arrival minutes describe a simulated hour. All orders start reserved.</p>
   </section>
   <section><h2>Warehouse</h2>
    <div className="filters">
    <form onSubmit={submit('')}><input name="name" required maxLength={80} placeholder="New warehouse name"/><button>Create warehouse</button></form>
    </div>
    <p>Your account #{account} / {email}. Share these details directly with the administrator to join a warehouse.</p>
   </section>
   </div>
   {(sites.isError||records.isError)&&<button onClick={()=>{sites.refetch();if(id)records.refetch()}}>Could not load records. Retry</button>}
   {(sites.isLoading||records.isLoading)&&<p>Loading records…</p>}
   {admin&&<section hidden={active!=='Setup'}><h2>Team access</h2>
    <p>Confirm the ID directly with your teammate. Emails are unverified. Viewers can read, operators can process stock and orders and change robot status, and managers can also register products and robots.</p>
    <form onSubmit={submit(base+'/members')}>
      <input name="account" required type="number" min="1" placeholder="User ID"/>
      <input name="email" required type="email" placeholder="Teammate email"/>
      <select name="role" aria-label="New role"><option>viewer</option><option>operator</option><option>manager</option></select>
      <button>Grant access</button>
    </form>
    {team.isError&&<p>Could not load team members.</p>}
    {team.data?.map(m=><div key={m.id} className="filters">
      <span>#{m.id} {m.email}</span>
      <select aria-label={'Role for '+m.email} value={m.role} onChange={e=>change.mutate({path:base+'/members',method:'PUT',body:{account:m.id,email:m.email,role:e.target.value}})}>
        <option>viewer</option><option>operator</option><option>manager</option>
      </select>
      <button onClick={()=>change.mutate({path:base+'/members/'+m.id,method:'DELETE'})}>Revoke</button>
    </div>)}
   </section>}
   {records.data&&!records.isError&&<div key={id}>
    <div hidden={active!=='Overview'}>
     <div className="metrics">
      <button type="button" onClick={()=>setTool('Stock')}><span>Available units</span><strong>{items.reduce((total,item)=>total+item.available,0).toLocaleString()}</strong><small>{items.length} products</small></button>
      <button type="button" onClick={()=>setTool('Orders')}><span>Reserved orders</span><strong>{orders.filter(order=>order.status==='reserved').length}</strong><small>{orders.length} total orders</small></button>
      <button type="button" onClick={()=>setTool('Robots')}><span>Saved robots</span><strong>{bots.length}</strong><small>{bots.filter(robot=>robot.status==='maintenance').length} in maintenance</small></button>
     </div>
     <section><h2>Plan your next shift</h2><div className="filters">
      {['AI assistant','Digital twin','Forecasts','Floor editor'].map(name=><button type="button" key={name} onClick={()=>setTool(name)}>{name}</button>)}
     </div></section>
    </div>
    <div hidden={active!=='AI assistant'}><Assistant site={base}/></div>
    <div hidden={active!=='Digital twin'}><Twin site={base}/></div>
    <div hidden={active!=='Forecasts'}><Predictions id={Number(id)} revision={records.dataUpdatedAt}/></div>
    <div hidden={active!=='Jobs'}><Jobs site={base} control={operate}/></div>
    <div hidden={active!=='Live shift'}><LiveShift site={base} control={operate}/></div>
    <div hidden={active!=='Simulator'}><Simulator site={base}/></div>
    <div hidden={active!=='Floor editor'}><Editor site={base} editable={manage} shelves={items.map(i=>i.shelf)} robots={bots.map(r=>r.code)}/></div>
    <section hidden={active!=='Stock'}><h2>Products & inventory</h2>
     {manage&&<form onSubmit={submit(base+'/products')}>
      <input name="sku" placeholder="SKU" {...code}/><input name="name" placeholder="Product name" required maxLength={80}/>
      <input name="shelf" placeholder="Shelf" {...code}/><button>Add product</button>
     </form>}
     {!!items.length&&<div className="scroll"><table><thead><tr><th>SKU</th><th>Product</th><th>Shelf</th><th>Available</th><th>Reserved</th><th>Receive stock</th></tr></thead>
      <tbody>{items.map(i=><tr key={i.id}><td>{i.sku}</td><td>{i.name}</td><td>{i.shelf}</td><td>{i.available}</td><td>{i.reserved}</td>
       <td>{operate&&<form onSubmit={submit(base+'/inventory/'+i.id+'/receive')}><input {...qty}/><button>Receive</button></form>}</td></tr>)}</tbody>
     </table></div>}
    </section>
    <section hidden={active!=='Orders'}><h2>Orders</h2>
     {!operate?null:items.some(i=>i.available)?<form onSubmit={submit(base+'/orders')}>
       <select aria-label="Order product" name="product_id">{items.filter(i=>i.available).map(i=><option key={i.id} value={i.id}>{i.sku} · {i.name}</option>)}</select>
       <input {...qty}/><button>Reserve order</button>
     </form>:<p>Receive stock to reserve an order.</p>}
     {!!orders.length&&<div className="scroll"><table><thead><tr><th>Order</th><th>SKU</th><th>Units</th><th>Status</th><th>Actions</th><th>Customer</th><th>Priority</th><th>Arrival</th></tr></thead>
      <tbody>{orders.map(o=><tr key={o.id}><td>#{o.id}</td><td>{items.find(i=>i.id===o.product_id)?.sku}</td><td>{o.quantity}</td><td>{o.status}</td>
      <td>{operate&&o.status==='reserved'&&<div className="filters">{['Fulfill','Cancel'].map(a=><button key={a} onClick={()=>change.mutate({path:base+'/orders/'+o.id+'/'+a.toLowerCase()})}>{a}</button>)}</div>}</td><td>{o.sample?.customer??'-'}</td><td>{o.sample?.priority??'-'}</td><td>{o.sample?'+'+o.sample.minute+' min':'-'}</td></tr>)}</tbody>
     </table></div>}
    </section>
    <section hidden={active!=='Robots'}><h2>Robot fleet</h2>
     {manage&&<form onSubmit={submit(base+'/robots')}><input name="code" placeholder="Robot ID" {...code}/>
      Battery % <input type="number" name="battery" aria-label="Battery percentage" required min={0} max={100} defaultValue={100}/><button>Register robot</button>
     </form>}
     {bots.map(r=><div className="filters" key={r.id}><b>{r.code}</b>{r.battery}%
      <select disabled={!operate} aria-label={r.code+' status'} value={r.status} onChange={e=>change.mutate({method:'PATCH',path:base+'/robots/'+r.id,body:{status:e.target.value}})}>
       {['idle','charging','maintenance'].map(state=><option key={state}>{state}</option>)}
      </select></div>)}
    </section>
   </div>}
  </fieldset>
 </div>
}


type Report={mode:string,trace:string[],lines:string[]}

function Assistant({site}:{site:string}){
 const [question,setQuestion]=useState('Warehouse overview')
 const [gemini,setGemini]=useState(false)
 const ask=useMutation({
   mutationFn:()=>api<Report>(site+'/assistant/ask',{
     method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({question,gemini})
   }),retry:false,onSettled:()=>setGemini(false)
 })
 return <section className="sim" aria-label="AI assistant">
   <h2>AI assistant</h2>
   <p>Ask about your stock, simulate a disruption or plan a shift. This tool cannot change saved records.</p>
   <form onSubmit={e=>{e.preventDefault();ask.mutate()}}>
    <input style={{flex:1,minWidth:0}} id="question" aria-label="Warehouse question" value={question} maxLength={500}
     disabled={ask.isPending} onChange={e=>{setQuestion(e.target.value);ask.reset()}}/>
    <button disabled={ask.isPending||question.trim().length<2}>{ask.isPending?'Checking...':'Ask assistant'}</button>
   </form>
   <label className="consent"><input type="checkbox" style={{width:'auto'}} checked={gemini} disabled={ask.isPending}
    onChange={e=>{setGemini(e.target.checked);ask.reset()}}/> Use Gemini for this question</label>
   <p>When enabled, Google receives your question. Leave out sensitive details. Saved records stay on the server.</p>
   <div aria-live="polite">
    {ask.isError&&<p role="alert">{ask.error.message}</p>}
    {ask.data&&<><strong>{[ask.data.mode,...ask.data.trace].join(' / ')}</strong>
     {ask.data.lines.map((line,i)=><p key={i}>{line}</p>)}</>}
   </div>
   <details className="ideas"><summary>Suggested questions</summary>
   <div className="filters">
    {['What should I restock this week and which robots should I inspect first?','What should I restock in 14 days?','Which robots need inspection?','Optimize my fleet for the fastest shift','Find a lean fleet','Warehouse overview','Lowest stock','Robot batteries','Reserved orders','What if an aisle is blocked?'].map(q=>
     <button key={q} style={{whiteSpace:"normal",maxWidth:"100%",height:"auto"}} disabled={ask.isPending} onClick={()=>{setQuestion(q);ask.reset();document.getElementById("question")?.focus()}}>{q.includes("and which")?"Restock & inspection plan":q}</button>)}
   </div>
   </details>
 </section>
}
