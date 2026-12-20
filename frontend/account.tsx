import {Planner} from './planner'
import {Preview} from './tracking'
import {useState, useEffect, type ReactNode} from 'react'
import {Ship,LogOut,ArrowRight} from 'lucide-react'
import {useQueryClient} from '@tanstack/react-query'
import {Button} from './button'

type Profile={email:string,role:string,id:number}
const base='/api/v1/auth/'
const channel=new BroadcastChannel('freightpilot-session')
channel.onmessage=()=>location.reload()

export async function request(input:string,options?:RequestInit){
 const res=await fetch(input,options)
 if(res.status===401)window.dispatchEvent(new Event('expired'))
 return res
}

export function Account({children}:{children:(user:Profile,exit:()=>void)=>ReactNode}){
 const cache=useQueryClient()
 const [user,setUser]=useState<Profile|null>(null)
 const [loading,setLoading]=useState(true)
 const [planning,plan]=useState(location.hash==='#planner'); const [preview,show]=useState(false); const [signup,setSignup]=useState(false)
 const [error,setError]=useState('')
 const [busy,setBusy]=useState(false)
 function reset(){
   cache.clear()
   setUser(null)
   setSignup(false)
 }
 useEffect(()=>{
   const expired=()=>{reset();setError('Session ended. Please sign in again.')}
   window.addEventListener('expired',expired)
   fetch(base+'me').then(async res=>{
     if(res.ok)setUser(await res.json())
     else if(res.status!==401)throw Error()
   }).catch(()=>setError('Cannot reach FreightPilot. Refresh to retry.')).finally(()=>setLoading(false))
   return ()=>window.removeEventListener('expired',expired)
 },[])
 async function exit(){
   try{
     const res=await fetch(base+'logout',{method:'POST'})
     if(!res.ok&&res.status!==401)throw Error()
     reset();channel.postMessage('changed')
   }catch{alert('Sign out failed. Check your connection and retry.')}
 }
 if(loading)return <p className="p-8">Checking session…</p>
 if(planning)return <div className="preview"><div className="row intro"><h1>Route planner</h1><button onClick={()=>{plan(false);history.replaceState(null,"","/")}}>Back to FreightPilot →</button></div><Planner/></div>; if(user)return children(user,exit)
 if(preview)return <Preview back={()=>show(false)}/>; return <div className="access">
 <section><div className="flex items-center gap-3 font-bold text-xl"><Ship/>FreightPilot</div>
 <div><small>FREIGHT OPERATIONS</small><h1>Your shipments,<br/>in one place.</h1>
 <p>Plan arrivals, monitor routes and review every update.</p></div>
 <svg viewBox="0 0 420 110" aria-hidden="true">
 <path d="M10 86 Q100 -35 205 58 T408 18" fill="none" stroke="#51dec4" strokeWidth="2" strokeDasharray="6 6"/>
 {[ [10,86],[205,58],[408,18] ].map(([x,y])=><circle key={x} cx={x} cy={y} r="6" fill="#51dec4"/>)}</svg></section>
 <div><form key={String(signup)} onSubmit={async e=>{
   e.preventDefault()
   const data=Object.fromEntries(new FormData(e.currentTarget))
   if(!data.owner_code)delete data.owner_code
   setBusy(true);setError('')
   try{
    const res=await fetch(base+(signup?'register':'login'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
    const body=await res.json()
    if(!res.ok){setError(body.detail||'Please check your details.');return}
    cache.clear();setUser(body);channel.postMessage('changed')
   }catch{setError('Connection failed. Try again.')}finally{setBusy(false)}
 }}>
 <h1>{signup?'Create account':'Sign in'}</h1>
 <p>{signup?'Start a private shipment register.':'Access your FreightPilot workspace.'}</p>
 <label>Email address<input required type="email" name="email" autoComplete="email" placeholder="you@example.com"/></label>
 <label>Password<input required type="password" name="password" minLength={12} maxLength={128} autoComplete={signup?'new-password':'current-password'}/></label>
 {signup&&<><small>Use 12 to 128 characters.</small><details><summary>Import existing shipments as owner</summary><label>One-time owner code<input type="password" name="owner_code" autoComplete="off"/></label></details></>}
 {error&&<p role="alert">{error}</p>}
 <Button disabled={busy}>{busy?'Please wait…':signup?'Create account':'Sign in'}<ArrowRight/></Button>
 <button className="switch" disabled={busy} type="button" onClick={()=>{setSignup(!signup);setError('')}}>{signup?'Already registered? Sign in':'Create account'}</button>
 <button type="button" className="switch" onClick={()=>show(true)}>Explore demo map →</button><button type="button" className="switch" onClick={()=>plan(true)}>Try route planner →</button></form></div></div>
}

export function Identity({user,exit}:{user:Profile,exit:()=>void}){
 return <div className="flex items-center gap-3 min-w-0"><span className="truncate max-w-40" title={user.email}>{user.email}</span>
 <b className="capitalize">{user.role}</b><button aria-label="Sign out" title="Sign out" onClick={exit}><LogOut/></button></div>
}


