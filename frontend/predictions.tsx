import {useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {request} from './account'

type Outlook={
 daily:number[],mae:number,baseline_mae:number,brier:number,baseline_brier:number,
 items:{sku:string,name:string,available:number,demand:number,depletion:number|null,shortage:number}[],
 robots:{code:string,battery:number,status:string,hours:number,vibration:number,risk:number|null}[]
}

export function Predictions({id,revision}:{id:number,revision:number}){
 const [days,setDays]=useState(7)
 const [all,setAll]=useState(false)
 const query=useQuery<Outlook>({
  queryKey:['predictions',id,revision,days],
  queryFn:async({signal})=>{
   const response=await request('/api/v1/warehouses/'+id+'/predictions?days='+days,{signal})
   if(!response.ok)throw Error('Forecast unavailable.')
   return response.json()
  },retry:false
 })
 const data=query.data
 const peak=Math.max(1,...(data?.daily??[]))
 return <section className="sim" aria-label="Predictive analytics">
  <div className="filters">
   <h2 style={{marginRight:'auto'}}>Predictive analytics</h2>
   <select aria-label="Forecast horizon" value={days} onChange={e=>setDays(Number(e.target.value))}>
    <option value={7}>Next 7 days</option><option value={14}>Next 14 days</option>
   </select>
  </div>
  <p><strong>Synthetic scenario</strong> · Uses saved stock, reservations and battery levels with simulated demand history and robot sensors. Predictions are for demonstration only.</p>
  {query.isPending&&<p role="status">Calculating forecast...</p>}
  {query.isError&&<p role="alert">Forecast unavailable. <button onClick={()=>query.refetch()}>Retry</button></p>}
  {data&&<>
   {data.items.length?<><p><strong>{Math.round(data.daily.reduce((a,b)=>a+b,0))} units</strong> of expected demand · <strong>{data.items.filter(i=>i.depletion!==null).length} of {data.items.length} SKUs</strong> projected to run out</p>
    <div style={{overflowX:'auto'}}>
     <div style={{display:'flex',gap:8,minWidth:days*50,alignItems:'end',padding:'12px 0'}} aria-label="Expected units per day">
      {data.daily.map((v,i)=><div key={i} style={{flex:1,textAlign:'center',fontSize:12}}>
       {v}<div style={{height:Math.max(2,v/peak*90),background:v===peak?'#0d9488':'#6485de',borderRadius:'5px 5px 0 0',margin:'4px auto',maxWidth:65}}/>
       Day {i+1}
      </div>)}
     </div>
    </div>
    <div className="scroll"><table><thead><tr><th>SKU</th><th>Product</th><th>Available</th><th>Demand</th><th>Runs out</th><th>Extra units needed</th></tr></thead>
     <tbody>{data.items.slice(0,all?undefined:5).map(i=><tr key={i.sku}>
      <td>{i.sku}</td><td>{i.name}</td><td>{i.available}</td><td>{i.demand}</td>
      <td>{i.depletion===null?'Beyond horizon':i.depletion===0?'Now':'Day '+i.depletion}</td><td>{i.shortage}</td>
     </tr>)}</tbody></table></div>
    {data.items.length>5&&<button onClick={()=>setAll(!all)}>{all?'Show first 5':'Show all '+data.items.length+' products'}</button>}
   </>:<p>Add products to forecast demand.</p>}
   <h3 style={{marginTop:18}}>Next-shift maintenance risk</h3>
   {data.robots.length?<div className="scroll"><table><thead><tr><th>Robot</th><th>Status</th><th>Battery</th><th>Simulated hours since service</th><th>Simulated vibration / 10</th><th>Risk</th></tr></thead>
    <tbody>{data.robots.map(r=><tr key={r.code}><td>{r.code}</td><td>{r.status}</td><td>{r.battery}%</td><td>{r.hours}</td><td>{r.vibration}</td>
     <td>{r.risk===null?'In maintenance':r.risk+'%'}</td></tr>)}</tbody>
   </table></div>:<p>Add robots to see maintenance scenarios.</p>}
   <details style={{marginTop:14}}><summary style={{cursor:'pointer'}}>Model performance on simulated data</summary>
    <p>Lower scores are better. These tests do not establish real-world accuracy.</p>
    {!!data.items.length&&<p>Demand · Ridge regression trained on 70 days and tested on the next 14. Mean absolute error per SKU per day was {data.mae} units vs {data.baseline_mae} for repeating the last week. The final forecast uses all 84 days and assumes no restocking.</p>}
    <p>Maintenance · Logistic regression trained on 2,400 shifts and tested on 600 others. Mean squared probability error (Brier score) was {data.brier} vs {data.baseline_brier} for predicting the same average risk every shift.</p>
   </details>
  </>}
 </section>
}
