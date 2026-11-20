/** Colour-coded Horizon Europe type of action (text shown as returned by the API). */
export function ActionTypeBadge({ value }: { value: string | null }) {
  if (!value) return null
  const style = value.startsWith('Research')
    ? 'bg-indigo-50 text-indigo-700 ring-indigo-100'
    : value.startsWith('Innovation')
      ? 'bg-sky-50 text-sky-700 ring-sky-100'
      : 'bg-slate-100 text-slate-700 ring-slate-200'
  return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${style}`}>{value}</span>
}
