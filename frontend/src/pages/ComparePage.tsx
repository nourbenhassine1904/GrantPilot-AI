import { useSearchParams } from 'react-router'

import { PageBadge } from '../components/PageBadge'
import { PageHeader } from '../components/PageHeader'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { TopicStatus } from '../components/TopicStatus'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { FIELD_LABELS, formatField } from '../utils/format'

const ROWS = [
  'title', 'call_id', 'action_type', 'domain', 'opening_date', 'deadline', 'indicative_budget',
  'expected_contribution_per_project', 'indicative_number_of_projects', 'requirements', 'source_document',
] as const

export function ComparePage() {
  const [params, setParams] = useSearchParams()
  const ids = (params.get('ids') ?? '').split(',').filter(Boolean)
  const catalog = useApi(() => api.searchCalls(), 'all-topics')
  const comparison = useApi(ids.length >= 2 ? () => api.compareCalls(ids) : null, ids.join(','))
  const data = comparison.data
  const topics = data ? Object.keys(data.title) : []

  function toggle(topicId: string) {
    const next = ids.includes(topicId) ? ids.filter((id) => id !== topicId) : [...ids, topicId]
    setParams(next.length ? { ids: next.join(',') } : {})
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Compare Opportunities"
        title="Compare topics side by side"
        description="Select at least two topics. Rows that differ are highlighted; each value shows the PDF page that proves it."
      />

      <section aria-labelledby="pick" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 id="pick" className="text-sm font-semibold text-slate-900">Topics in the catalog</h2>
        {catalog.loading && <p className="mt-3 text-sm text-slate-500">Loading topics…</p>}
        {catalog.error && <div className="mt-3"><ErrorState message={catalog.error} /></div>}
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {catalog.data?.results.map((topic) => (
            <label key={topic.topic_id} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm transition ${ids.includes(topic.topic_id) ? 'border-brand-500 bg-brand-50/50' : 'border-slate-200 hover:bg-slate-50'}`}>
              <input type="checkbox" checked={ids.includes(topic.topic_id)} onChange={() => toggle(topic.topic_id)} className="mt-0.5 h-4 w-4 accent-brand-600" />
              <span className="min-w-0">
                <span className="block font-mono text-xs text-slate-500">{topic.topic_id}</span>
                <span className="block font-medium text-slate-900">{topic.title}</span>
              </span>
            </label>
          ))}
        </div>
      </section>

      {ids.length < 2 && <EmptyState title="Select at least two topics">The comparison table appears here.</EmptyState>}
      {comparison.loading && <LoadingState label="Comparing…" />}
      {comparison.error && <ErrorState message={comparison.error} />}
      {data && ids.length >= 2 && (
        <section aria-labelledby="table" className="space-y-2">
          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1.5"><span className="h-3 w-3 rounded-sm bg-amber-100 ring-1 ring-amber-300" /> Values differ</span>
            <span className="inline-flex items-center gap-1.5"><span className="italic text-slate-400">Not found</span> = absent from the source</span>
          </div>
          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
            <h2 id="table" className="sr-only">Comparison</h2>
            <table className="w-full min-w-[44rem] text-left text-sm">
              <thead className="sticky top-0 bg-slate-50 text-xs text-slate-600">
                <tr>
                  <th className="sticky left-0 w-48 bg-slate-50 px-4 py-3 font-medium">Field</th>
                  {topics.map((id) => (
                    <th key={id} className="px-4 py-3 font-mono font-medium">{id}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                <tr className="align-top">
                  <th scope="row" className="sticky left-0 bg-white px-4 py-3 font-medium text-slate-700">Status</th>
                  {topics.map((id) => (
                    <td key={id} className="px-4 py-3">
                      <TopicStatus opening={data.opening_date?.[id] as string | null} deadline={data.deadline?.[id] as string | null} />
                    </td>
                  ))}
                </tr>
                {ROWS.map((field) => {
                  const values = topics.map((id) => data[field]?.[id] ?? null)
                  const differs = new Set(values.map((v) => JSON.stringify(v))).size > 1
                  return (
                    <tr key={field} className={`align-top ${differs ? 'bg-amber-50/60' : ''}`}>
                      <th scope="row" className={`sticky left-0 px-4 py-3 font-medium text-slate-700 ${differs ? 'bg-amber-50' : 'bg-white'}`}>
                        {FIELD_LABELS[field]}
                        <span className={`mt-1 block text-[11px] font-normal ${differs ? 'text-amber-700' : 'text-slate-400'}`}>
                          {differs ? 'Differs' : 'Same for all'}
                        </span>
                      </th>
                      {topics.map((id, i) => {
                        const value = values[i]
                        const pages = data.field_pages[id]?.[field]
                        return (
                          <td key={id} className="px-4 py-3 text-slate-900">
                            {value == null ? (
                              <span className="italic text-slate-400">Not found</span>
                            ) : field === 'requirements' && Array.isArray(value) ? (
                              <details className="text-xs text-slate-700">
                                <summary className="cursor-pointer font-medium text-brand-700">{value.length} condition{value.length === 1 ? '' : 's'} · show verbatim text</summary>
                                <ul className="mt-2 list-disc space-y-1.5 pl-4 leading-relaxed">
                                  {value.map((item) => <li key={String(item)}>{String(item)}</li>)}
                                </ul>
                              </details>
                            ) : (
                              <span className="flex flex-wrap items-center gap-2">
                                {formatField(field, value)}
                                {field !== 'requirements' && <PageBadge pages={pages} />}
                              </span>
                            )}
                            {field === 'requirements' && <div className="mt-2"><PageBadge pages={pages} /></div>}
                          </td>
                        )
                      })}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
