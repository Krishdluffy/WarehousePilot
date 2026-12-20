import {useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {request} from './account'
import {Button} from './button'
import {Send, Sparkles} from 'lucide-react'

type Reply={answer:string[],steps:string[],source?:string}
const examples=['Show my shipments','Which shipments are overdue?','Find the fastest route from Mumbai to Rotterdam avoiding Suez','Find cheaper routes for delayed shipments']
export function Assistant(){
 const [question,setQuestion]=useState('')
 const [gemini,useModel]=useState(false)
 const [pending,wait]=useState(false)
 const [error,fail]=useState('')
 const [turns,add]=useState<{q:string,r:Reply}[]>([])
 const {data}=useQuery<{gemini:boolean,model:string}>({queryKey:['assistant-mode'],queryFn:async()=>{
   const res=await request('/api/v1/assistant/status')
   if(!res.ok)throw Error()
   return res.json()
 }})
 async function send(){
   const q=question.trim()
   if(q.length<2||pending)return
   fail('');wait(true)
   try{
     const res=await request('/api/v1/assistant/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,gemini:gemini&&!!data?.gemini})})
     const r=await res.json()
     if(!res.ok){fail(r.detail||'Request failed.');return}
     add(old=>[{q,r},...old].slice(0,8));setQuestion('')
   }catch{fail('Cannot reach the assistant. Retry in a moment.')}
   finally{wait(false)}
 }
 return <div className="copilot">
 <section className="panel">
 <div className="row"><h2 className="flex items-center gap-2"><Sparkles/>Operations assistant</h2>
 {data?.gemini?<select disabled={pending} aria-label="Assistant mode" value={gemini?'gemini':'local'} onChange={e=>useModel(e.target.value==='gemini')}><option value="local">Local rules</option><option value="gemini">Gemini</option></select>:<small>LangGraph · Local rules</small>}</div>
 <p>{gemini&&data?.gemini?'Your question goes to Google Gemini. Leave out private details.':'Local mode understands shipment IDs, delays and simple route questions. No Gemini request.'}</p>
 <div className="prompts">{examples.map(q=><button disabled={pending} key={q} onClick={()=>setQuestion(q)}>{q}</button>)}</div>
 <form onSubmit={e=>{e.preventDefault();send()}}><input required minLength={2} maxLength={500} aria-label="Question" placeholder="Ask about a shipment or route" value={question} disabled={pending} onChange={e=>setQuestion(e.target.value)}/><Button disabled={pending||question.trim().length<2}><Send/>{pending?'Checking…':'Ask'}</Button></form>
 <small>Each question runs independently. Read-only access · ETA checks use UTC.</small>
 {error&&<p role="alert">{error}</p>}
 </section>
 <div aria-live="polite">{turns.map(({q,r},i)=><section key={i} className="panel mt-4">
 <h2>{q}</h2><small>{r.steps.join(' → ')}{r.source?' · '+(r.source==='neo4j'?'Neo4j':'Sample graph'):''}</small>
 {r.answer.map((line,n)=><div className="mt-3" key={n}>{line}</div>)}</section>)}</div>
 </div>
}
