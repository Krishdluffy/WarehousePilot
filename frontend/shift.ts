export type Cell={id:string,kind:'Shelf'|'Robot'|'Packing',x:number,y:number,battery?:number}
export type Layout={name:string,cells:Cell[]}
const products=['Wireless mouse','USB-C hub','Desk lamp','Laptop stand','Keycaps','HDMI cable','Earbuds','Phone case','Power bank','Webcam','Travel adapter','Keyboard','Microphone','Cable ties','USB drive','Tablet sleeve','Tripod','Screen guard']
const stock=[68,42,35,9,52,84,41,75,80,38,55,72,39,67,12,51,82,46]
export const duration=18*12+2
export const startTick=52
export function shift(layout:Layout,tick:number){
 const shelves=layout.cells.filter(c=>c.kind==='Shelf')
 const bots=layout.cells.filter(c=>c.kind==='Robot')
 const stations=layout.cells.filter(c=>c.kind==='Packing')
 const orders=Array.from({length:54},(_,i)=>{
   const wave=Math.floor(i/3), lane=i%3
   const slot=lane*6+(wave*5+lane*2)%6
   const age=tick-wave*12-lane
   const status=age<0?'Queued':age<8?'Picking':age<12?'Packing':'Completed'
   return {id:'WP-'+(1041+i),status,age,slot,product:products[slot],shelf:shelves[slot].id,
     robot:bots[lane].id,station:stations[i%2].id,qty:1+(i*7+wave)%3}
 })
 const inventory=shelves.map((c,i)=>({...c,product:products[i],units:stock[i]-orders.filter(o=>o.slot===i&&o.age>=8).reduce((n,o)=>n+o.qty,0)}))
 const robots=bots.map((c,i)=>{
   const job=orders.find(o=>o.robot===c.id&&o.status==='Picking')
   const last=orders.filter(o=>o.robot===c.id&&o.age>=8).at(-1)
   const from=last?shelves[last.slot].x:c.x
   const to=job?shelves[job.slot].x:from
   const x=job?from+(to-from)*Math.min(1,job.age/6):from
   return {...c,x,to,job,battery:Math.max(0,c.battery!-Math.floor(tick/7))}
 })
 const done=orders.filter(o=>o.status==='Completed').length
 const low=inventory.filter(c=>c.units<=10).length
 const history=Array.from({length:11},(_,i)=>orders.filter(o=>o.age>=12&&Math.floor((tick-o.age+12)/20)===i).length)
 return {orders,inventory,robots,stations,done,low,history}
}
export type Snapshot=ReturnType<typeof shift>
