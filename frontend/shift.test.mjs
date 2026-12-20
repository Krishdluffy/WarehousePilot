// Run from frontend with Node 22.16+ using node --experimental-strip-types shift.test.mjs
import assert from 'node:assert/strict'
import {shift,duration} from './shift.ts'
const cells=[]
for(const zone of 'ABC')for(let i=1;i<=6;i++)cells.push({kind:'Shelf',id:zone+'0'+i,x:2*i})
for(let i=1;i<=3;i++)cells.push({kind:'Robot',id:'R0'+i,x:i,battery:90})
for(let i=1;i<=2;i++)cells.push({kind:'Packing',id:'P0'+i})
const total=s=>s.inventory.reduce((sum,item)=>sum+item.units,0)
const initial=total(shift({cells},0))
let completed=0
for(let tick=0;tick<=duration;tick++){
 const s=shift({cells},tick)
 assert.equal(s.orders.length,54)
 assert.ok(s.done>=completed)
 completed=s.done
 assert.equal(s.history.reduce((a,b)=>a+b,0),completed)
 assert.equal(s.robots.filter(r=>r.job).length,s.orders.filter(o=>o.status==='Picking').length)
 assert.ok(s.inventory.every(c=>c.units>=0))
 const picked=s.orders.filter(o=>['Packing','Completed'].includes(o.status))
 assert.equal(total(s)+picked.reduce((n,o)=>n+o.qty,0),initial)
}
assert.equal(completed,54)
console.log('Validated',duration+1,'shift states')
