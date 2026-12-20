import {Moon,Sun} from 'lucide-react'
import {useState} from 'react'

export function ThemeSwitch(){
 const root=document.documentElement
 const [dark,setDark]=useState(()=>root.classList.contains('dark'))
 const label=dark?'Light mode':'Dark mode'
 function toggle(){
   root.classList.toggle('dark',!dark)
   setDark(!dark)
   try{localStorage.setItem('warehousepilot-theme',dark?'light':'dark')}catch{}
 }
 return <button type="button" className="themeSwitch" onClick={toggle} aria-label={label} title={label}>
   {dark?<Sun/>:<Moon/>}<span className="themeLabel">{label}</span>
 </button>
}
