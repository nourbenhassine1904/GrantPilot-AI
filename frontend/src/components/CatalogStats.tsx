import { CalendarClock, CircleCheck, Clock, Layers, Lock } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Link } from 'react-router'

import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import type { CallSummary } from '../types/api'
import { formatBudget, formatDate } from '../utils/format'
import { callStatus, daysUntil, TODAY } from '../utils/status'
import { PageBadge } from './PageBadge'
import { TopicStatus } from './TopicStatus'

interface Stats {
  total: number
  open: number
  upcoming: number
  closed: number
  documents: number
  nextDeadlines: CallSummary[]
}

/** Live figures and upcoming deadlines read from GET /calls (nothing is hard-coded). */
export function CatalogStats() {
  const { data, error } = useApi<Stats>(async () => {
    const { results } = await api.searchCalls()
    const status = results.map((t) => callStatus(t.opening_date, t.deadline))
    return {
      total: results.length,
      open: status.filter((s) => s === 'open').length,
      upcoming: status.filter((s) => s === 'upcoming').length,
      closed: status.filter((s) => s === 'closed').length,
      documents: new Set(results.map((t) => t.source_document)).size,
      nextDeadlines: results.filter((t) => t.deadline && t.deadline >= TODAY)
        .sort((a, b) => a.deadline!.localeCompare(b.deadline!)),
    }
  }, 'catalog-stats')

  return (
    <div className="space-y-4">
      <section aria-label="Catalog status" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat icon={Layers} label="Topics in catalog" value={data?.total} error={!!error} hint={data && `${data.documents} source document${data.documents === 1 ? '' : 's'}`} />
        <Stat icon={CircleCheck} label="Open now" value={data?.open} error={!!error} />
        <Stat icon={Clock} label="Upcoming" value={data?.upcoming} error={!!error} />
        <Stat icon={Lock} label="Closed" value={data?.closed} error={!!error} />
      </section>

      <section aria-labelledby="deadlines" className="rounded-2xl border border-slate-200 bg-white p-5">
        <h2 id="deadlines" className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <CalendarClock className="h-4 w-4 text-brand-600" /> Upcoming deadlines
        </h2>
        {!data && !error && <p className="mt-3 text-sm text-slate-500">Loading…</p>}
        {error && <p className="mt-3 text-sm text-rose-600">Unavailable: {error}</p>}
        {data && data.nextDeadlines.length === 0 && (
          <p className="mt-3 text-sm text-slate-600">No upcoming deadline in the catalog.</p>
        )}
        <ul className="mt-3 divide-y divide-slate-100">
          {data?.nextDeadlines.map((t) => (
            <li key={t.topic_id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
              <div className="w-28 shrink-0">
                <p className="text-sm font-semibold text-slate-900">{formatDate(t.deadline)}</p>
                <p className="text-xs text-slate-500">in {daysUntil(t.deadline!)} days</p>
              </div>
              <div className="min-w-0 flex-1">
                <Link to={`/explorer/${encodeURIComponent(t.topic_id)}`} className="block truncate text-sm font-medium text-slate-900 hover:text-brand-700">
                  {t.title}
                </Link>
                <p className="font-mono text-xs text-slate-500">{t.topic_id}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <TopicStatus opening={t.opening_date} deadline={t.deadline} />
                <span className="text-xs text-slate-600">{formatBudget(t.indicative_budget)}</span>
                <PageBadge pages={t.field_pages.deadline} document={t.source_document} />
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

function Stat({ icon: Icon, label, value, error, hint }: { icon: LucideIcon; label: string; value?: number; error: boolean; hint?: string }) {
  return (
    <div className="flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-5">
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-navy-900 text-brand-500">
        <Icon className="h-5 w-5" />
      </span>
      <div>
        <p className="text-xs text-slate-500">{label}</p>
        <p className="mt-0.5 text-lg font-semibold text-slate-900">
          {value ?? (error ? <span className="text-sm font-medium text-rose-600">Unavailable</span> : <span className="inline-block h-5 w-10 animate-pulse rounded bg-slate-200 align-middle" />)}
        </p>
        {hint && <p className="text-xs text-slate-500">{hint}</p>}
      </div>
    </div>
  )
}
