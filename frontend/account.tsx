import {ThemeSwitch} from './theme'
import {useState, useEffect, type ReactNode} from 'react'
import {Warehouse,LogOut,ArrowRight} from 'lucide-react'
import {useQueryClient} from '@tanstack/react-query'
import {Button} from './button'

type Profile={email:string,role:string,id:number}
const base='/api/v1/auth/'
const channel=new BroadcastChannel('warehousepilot-session')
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
 const [signup,setSignup]=useState(false)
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
   }).catch(()=>setError('Cannot reach WarehousePilot. Refresh to retry.')).finally(()=>setLoading(false))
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
 if(user)return children(user,exit)
 return <div className="access"><ThemeSwitch/>
 <section><div className="flex items-center gap-3 font-bold text-xl"><Warehouse/>WarehousePilot</div>
 <div><small>WAREHOUSE SIMULATION</small><h1>Plan a shift.<br/>Test the floor.</h1>
 <p>Compare robot routes, spot stock shortages and test changes before running a shift.</p></div>
 <svg viewBox="0 0 480 225" aria-hidden="true">
 <defs><pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="#7896c1" opacity=".35"/></pattern></defs>
 <g transform="translate(238 10) matrix(1 .46 -1 .46 0 0)">
 <rect width="224" height="224" rx="10" fill="#1a3655" stroke="#82b0d3"/><rect width="224" height="224" fill="url(#grid)"/>
 <path d="M15 176 H80 V80 H208 V145" fill="none" stroke="#55efd4" strokeWidth="4" strokeDasharray="7 5"/>
 {[25,107,180].map(y=>[20,110].map(x=><g key={x+'-'+y} transform={'translate('+x+' '+y+')'}>
 {[0,24,48].map(n=><g key={n} transform={'translate('+n+' 0)'}>
 <path d="M0 0L-14 -14H8L22 0V24H0Z" fill="#a99bff"/><path d="M0 0L-14 -14V10L0 24" fill="#6253bd"/><rect width="22" height="24" fill="#8273df"/><path d="M11 1V23" stroke="#aca4fa" strokeWidth="4"/>
 </g>)}</g>))}
 {[[80,80],[208,145],[15,176]].map(([x,y])=><g key={x} transform={'translate('+x+' '+y+')'}><rect x="-12" y="-12" width="24" height="24" rx="6" fill="#63efd4" stroke="#103751" strokeWidth="3"/><circle r="5" fill="#12415b"/></g>)}
 </g></svg></section>
 <div><form key={String(signup)} onSubmit={async e=>{
   e.preventDefault()
   const data=Object.fromEntries(new FormData(e.currentTarget))

   setBusy(true);setError('')
   try{
    const res=await fetch(base+(signup?'register':'login'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
    const body=await res.json()
    if(!res.ok){setError(body.detail||'Please check your details.');return}
    cache.clear();setUser(body);channel.postMessage('changed')
   }catch{setError('Connection failed. Try again.')}finally{setBusy(false)}
 }}>
 <h1>{signup?'Create account':'Sign in'}</h1>
 <p>{signup?'Create your warehouse workspace.':'Access your WarehousePilot workspace.'}</p>
 <label>Email address<input required type="email" name="email" autoComplete="email" placeholder="you@example.com"/></label>
 <label>Password<input required type="password" name="password" minLength={12} maxLength={128} autoComplete={signup?'new-password':'current-password'}/></label>
 {signup&&<><small>Use 12 to 128 characters.</small></>}
 {error&&<p role="alert">{error}</p>}
 <Button disabled={busy}>{busy?'Please wait…':signup?'Create account':'Sign in'}<ArrowRight/></Button>
 <button className="switch" disabled={busy} type="button" onClick={()=>{setSignup(!signup);setError('')}}>{signup?'Already registered? Sign in':'Create account'}</button>
 </form></div></div>
}

export function Identity({user,exit}:{user:Profile,exit:()=>void}){
 return <div className="flex items-center gap-3 min-w-0"><span className="truncate max-w-40" title={user.email}>{user.email}</span>
 <b className="capitalize">{user.role}</b><button aria-label="Sign out" title="Sign out" onClick={exit}><LogOut/></button></div>
}


