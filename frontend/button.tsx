import type {ComponentProps} from 'react'
import {Slot} from '@radix-ui/react-slot'
import {cva} from 'class-variance-authority'

const styles=cva("inline-flex items-center justify-center gap-2 rounded-lg px-4 h-10 font-semibold transition disabled:opacity-50",{
 variants:{variant:{default:"bg-teal-700 text-white hover:bg-teal-800",outline:"border border-current/20 hover:opacity-75"}},
 defaultVariants:{variant:"default"}
})
export function Button({asChild,variant,...props}:ComponentProps<'button'> & {asChild?:boolean,variant?:'default'|'outline'}){
 const Comp=asChild?Slot:'button'
 return <Comp className={styles({variant})} {...props}/>
}
