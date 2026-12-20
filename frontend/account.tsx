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
 <div><small>FULFILLMENT LAB</small><h1>Explore the<br/>warehouse floor.</h1>
 <p>Inspect robot positions and storage zones in a sample facility.</p></div>
 <svg viewBox="0 0 420 110" aria-hidden="true">
 <path d="M10 86 Q100 -35 205 58 T408 18" fill="none" stroke="#51dec4" strokeWidth="2" strokeDasharray="6 6"/>
 {[ [10,86],[205,58],[408,18] ].map(([x,y])=><circle key={x} cx={x} cy={y} r="6" fill="#51dec4"/>)}</svg></section>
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


