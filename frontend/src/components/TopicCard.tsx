import { CalendarClock, Check, Euro, Plus } from 'lucide-react'
import { Link } from 'react-router'

import type { CallSummary } from '../types/api'
import { formatBudget, formatDate } from '../utils/format'
import { ActionTypeBadge } from './ActionTypeBadge'
import { PageBadge } from './PageBadge'
import { TopicStatus } from './TopicStatus'

interface TopicCardProps {
  topic: CallSummary
  selected: boolean
  onToggleCompare: () => void
}

export function TopicCard({ topic, selected, onToggleCompare }: TopicCardProps) {
  const pages = topic.field_pages
  return (
    <article className={`rounded-2xl border bg-white p-5 shadow-sm transition ${selected ? 'border-brand-500 ring-1 ring-brand-500' : 'border-slate-200 hover:border-slate-300'}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-mono text-xs font-medium text-slate-500">{topic.topic_id}</p>
          <Link to={`/explorer/${encodeURIComponent(topic.topic_id)}`} className="mt-1 block text-base font-semibold text-slate-900 hover:text-brand-700">
            {topic.title ?? 'Untitled topic'}
          </Link>
        </div>
        <button
          type="button"
          onClick={onToggleCompare}
          aria-pressed={selected}
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${selected ? 'bg-brand-600 text-white hover:bg-brand-700' : 'border border-slate-200 text-slate-700 hover:bg-slate-50'}`}
        >
          {selected ? <Check className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
          {selected ? 'Selected' : 'Compare'}
        </button>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <TopicStatus opening={topic.opening_date} deadline={topic.deadline} />
        <ActionTypeBadge value={topic.action_type} />
        {topic.domain && <span className="text-xs text-slate-500">{topic.domain}</span>}
      </div>

      <dl className="mt-4 grid gap-3 border-t border-slate-100 pt-4 text-sm sm:grid-cols-3">
        <Fact icon={CalendarClock} label="Opening" value={formatDate(topic.opening_date)} pages={pages.opening_date} />
        <Fact icon={CalendarClock} label="Deadline" value={formatDate(topic.deadline)} pages={pages.deadline} />
        <Fact icon={Euro} label="Total budget" value={formatBudget(topic.indicative_budget)} pages={pages.indicative_budget} />
      </dl>
    </article>
  )
}

function Fact({ icon: Icon, label, value, pages }: { icon: typeof Euro; label: string; value: string; pages?: number[] }) {
  return (
    <div>
      <dt className="flex items-center gap-1.5 text-xs text-slate-500">
        <Icon className="h-3.5 w-3.5" aria-hidden="true" /> {label}
      </dt>
      <dd className="mt-1 flex flex-wrap items-center gap-2 font-medium text-slate-900">
        {value} <PageBadge pages={pages} />
      </dd>
    </div>
  )
}
