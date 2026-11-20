import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

interface InfoCardProps {
  icon: LucideIcon
  title: string
  children: ReactNode
}

/** Static presentation card (describes the product, never funding data). */
export function InfoCard({ icon: Icon, title, children }: InfoCardProps) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex items-center gap-3">
        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
          <Icon className="h-[18px] w-[18px]" />
        </span>
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      </div>
      <p className="mt-3 text-sm leading-relaxed text-slate-600">{children}</p>
    </div>
  )
}
