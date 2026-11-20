import { FileText } from 'lucide-react'

import { formatPages } from '../utils/format'

/** Physical PDF page(s) that prove a value; renders nothing when no page is recorded. */
export function PageBadge({ pages, document }: { pages?: number[]; document?: string }) {
  const label = formatPages(pages)
  if (!label) return null
  return (
    <span
      className="inline-flex shrink-0 items-center gap-1 rounded-md bg-brand-50 px-1.5 py-0.5 text-[11px] font-medium text-brand-700 ring-1 ring-brand-100"
      title={document ? `${document}, ${label}` : `Source ${label}`}
    >
      <FileText className="h-3 w-3" aria-hidden="true" />
      {label}
    </span>
  )
}
