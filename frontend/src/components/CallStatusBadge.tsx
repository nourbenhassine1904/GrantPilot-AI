import type { CallStatus } from '../utils/status'

const STYLE: Record<CallStatus, { label: string; className: string }> = {
  open: { label: 'Open', className: 'bg-emerald-50 text-emerald-700 ring-emerald-200' },
  upcoming: { label: 'Upcoming', className: 'bg-amber-50 text-amber-800 ring-amber-200' },
  closed: { label: 'Closed', className: 'bg-slate-100 text-slate-600 ring-slate-200' },
  unknown: { label: 'Dates not found', className: 'bg-slate-50 text-slate-500 ring-slate-200' },
}

/** Status computed from the catalog dates; `detail` adds e.g. "closes in 12 days". */
export function CallStatusBadge({ status, detail }: { status: CallStatus; detail?: string }) {
  const style = STYLE[status]
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${style.className}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {style.label}
      {detail && <span className="font-normal opacity-80">· {detail}</span>}
    </span>
  )
}
