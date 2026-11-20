import type { ApiStatus } from '../hooks/useApiHealth'

const STYLES: Record<ApiStatus, { label: string; dot: string; text: string }> = {
  checking: { label: 'Checking API…', dot: 'bg-slate-400 animate-pulse', text: 'text-slate-600' },
  online: { label: 'API online', dot: 'bg-emerald-500', text: 'text-emerald-700' },
  'no-catalog': { label: 'API online · catalog missing', dot: 'bg-amber-500', text: 'text-amber-700' },
  offline: { label: 'API offline', dot: 'bg-rose-500', text: 'text-rose-700' },
}

export function StatusBadge({ status }: { status: ApiStatus }) {
  const style = STYLES[status]
  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium ${style.text}`}
      role="status"
    >
      <span className={`h-2 w-2 rounded-full ${style.dot}`} aria-hidden="true" />
      {style.label}
    </span>
  )
}
