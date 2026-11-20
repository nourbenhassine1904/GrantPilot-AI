import { GitCompareArrows, RotateCcw, Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'

import { PageHeader } from '../components/PageHeader'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { TopicCard } from '../components/TopicCard'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import type { SearchFilters } from '../types/api'

const FILTER_KEYS = ['keyword', 'domain', 'action_type', 'deadline_from', 'deadline_to'] as const
const ACTION_TYPES = ['Research and Innovation Actions', 'Innovation Actions', 'Coordination and Support Actions']
const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 focus:outline-none'

export function ExplorerPage() {
  const [params, setParams] = useSearchParams()
  const filters: SearchFilters = Object.fromEntries(
    FILTER_KEYS.map((key) => [key, params.get(key) ?? undefined]).filter(([, value]) => value),
  )
  const [draft, setDraft] = useState<SearchFilters>(filters)
  const [selected, setSelected] = useState<string[]>([])
  const search = useApi(() => api.searchCalls(filters), params.toString())

  function submit(event: FormEvent) {
    event.preventDefault()
    setParams(Object.fromEntries(Object.entries(draft).filter(([, value]) => value)) as Record<string, string>)
  }

  function reset() {
    setDraft({})
    setParams({})
  }

  function toggle(topicId: string) {
    setSelected((current) => (current.includes(topicId) ? current.filter((id) => id !== topicId) : [...current, topicId]))
  }

  const field = (key: keyof SearchFilters) => ({
    id: key,
    value: draft[key] ?? '',
    onChange: (event: { target: { value: string } }) => setDraft({ ...draft, [key]: event.target.value }),
  })

  return (
    <div className="space-y-6 pb-24">
      <PageHeader
        eyebrow="Funding Explorer"
        title="Find funding topics"
        description="Search the catalog by topic ID, call ID, keyword, destination, type of action or deadline. Every value links to the PDF page that proves it."
      />

      <form onSubmit={submit} className="grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:grid-cols-6">
        <label className="md:col-span-3" htmlFor="keyword">
          <span className="mb-1 block text-xs font-medium text-slate-600">Keyword or ID</span>
          <input {...field('keyword')} className={inputClass} placeholder="e.g. smart buildings, HORIZON-CL5-2026-09" />
        </label>
        <label className="md:col-span-3" htmlFor="domain">
          <span className="mb-1 block text-xs font-medium text-slate-600">Destination</span>
          <input {...field('domain')} className={inputClass} placeholder="e.g. energy use" />
        </label>
        <label className="md:col-span-2" htmlFor="action_type">
          <span className="mb-1 block text-xs font-medium text-slate-600">Type of action</span>
          <select {...field('action_type')} className={inputClass}>
            <option value="">Any</option>
            {ACTION_TYPES.map((type) => <option key={type}>{type}</option>)}
          </select>
        </label>
        <label className="md:col-span-2" htmlFor="deadline_from">
          <span className="mb-1 block text-xs font-medium text-slate-600">Deadline from</span>
          <input {...field('deadline_from')} type="date" className={inputClass} />
        </label>
        <label className="md:col-span-2" htmlFor="deadline_to">
          <span className="mb-1 block text-xs font-medium text-slate-600">Deadline to</span>
          <input {...field('deadline_to')} type="date" className={inputClass} />
        </label>
        <div className="flex flex-wrap gap-2 md:col-span-6">
          <button type="submit" className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 focus-visible:outline-none">
            <Search className="h-4 w-4" /> Search
          </button>
          <button type="button" onClick={reset} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
            <RotateCcw className="h-4 w-4" /> Reset
          </button>
        </div>
      </form>

      <section aria-live="polite" className="space-y-3">
        {search.loading && !search.data && <LoadingState label="Searching the catalog…" />}
        {search.error && <ErrorState message={search.error} />}
        {search.data && (
          <>
            <p className="text-sm text-slate-600">
              <span className="font-semibold text-slate-900">{search.data.count}</span> topic{search.data.count === 1 ? '' : 's'} found
            </p>
            {search.data.count === 0 ? (
              <EmptyState title="No topic matches these filters">
                The answer is not in the catalog for this search. Try a broader keyword or remove a filter.
              </EmptyState>
            ) : (
              <div className="grid gap-4">
                {search.data.results.map((topic) => (
                  <TopicCard key={topic.topic_id} topic={topic} selected={selected.includes(topic.topic_id)} onToggleCompare={() => toggle(topic.topic_id)} />
                ))}
              </div>
            )}
          </>
        )}
      </section>

      {selected.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-10 border-t border-slate-200 bg-white/95 px-4 py-3 backdrop-blur lg:pl-64">
          <div className="mx-auto flex max-w-6xl items-center justify-between gap-3">
            <p className="text-sm text-slate-700">
              <span className="font-semibold">{selected.length}</span> selected {selected.length < 2 && '· select at least 2 to compare'}
            </p>
            <Link
              to={`/compare?ids=${selected.map(encodeURIComponent).join(',')}`}
              aria-disabled={selected.length < 2}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium ${selected.length < 2 ? 'pointer-events-none bg-slate-200 text-slate-500' : 'bg-brand-600 text-white hover:bg-brand-700'}`}
            >
              <GitCompareArrows className="h-4 w-4" /> Compare
            </Link>
          </div>
        </div>
      )}
    </div>
  )
}
