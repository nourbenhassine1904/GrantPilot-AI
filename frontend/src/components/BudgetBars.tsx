import { Link } from 'react-router'

import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { formatBudget, formatDate } from '../utils/format'
import { callStatus } from '../utils/status'
import { TopicStatus } from './TopicStatus'

/** Total indicative budget per catalog topic (GET /calls), one hue, largest first. Nothing is hard-coded. */
export function BudgetBars() {
  const { data, error } = useApi(api.searchCalls, 'budget-bars')
  const rows = (data?.results ?? []).filter((t) => t.indicative_budget != null)
    .sort((a, b) => b.indicative_budget! - a.indicative_budget!)
  const max = Math.max(...rows.map((t) => t.indicative_budget!), 1)
  const total = rows.reduce((sum, t) => sum + t.indicative_budget!, 0)

  return (
    <section aria-labelledby="budgets" className="rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="budgets" className="text-sm font-semibold text-slate-900">Total indicative budget per topic</h2>
        {rows.length > 0 && <p className="text-xs text-slate-500">{formatBudget(total)} across {rows.length} topics · EUR million, whole topic</p>}
      </div>
      {!data && !error && <p className="mt-3 text-sm text-slate-500" role="status">Loading…</p>}
      {error && <p className="mt-3 text-sm text-rose-600">Unavailable: {error}</p>}
      <ul className="mt-4 space-y-3">
        {rows.map((t) => (
          <li key={t.topic_id} className="budget-row">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <Link to={`/explorer/${encodeURIComponent(t.topic_id)}`} className="font-mono font-medium text-slate-700 hover:text-brand-700">{t.topic_id}</Link>
              <span className="flex items-center gap-2">
                <TopicStatus opening={t.opening_date} deadline={t.deadline} />
                <span className="font-semibold text-slate-900">{formatBudget(t.indicative_budget)}</span>
              </span>
            </div>
            <div className="mt-1.5 h-2.5 rounded-full bg-slate-100"
              title={`${t.title ?? t.topic_id}\n${formatBudget(t.indicative_budget)} · ${callStatus(t.opening_date, t.deadline)} · deadline ${formatDate(t.deadline)}`}>
              <div className="h-full rounded-full bg-brand-600" style={{ width: `${(t.indicative_budget! / max) * 100}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
