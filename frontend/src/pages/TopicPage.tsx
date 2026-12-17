import { ArrowLeft, GitCompareArrows, Quote } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { ActionTypeBadge } from '../components/ActionTypeBadge'
import { DocumentsSection, EligibilitySection } from '../components/Compliance'
import { PageBadge } from '../components/PageBadge'
import { ErrorState, LoadingState } from '../components/States'
import { TopicStatus } from '../components/TopicStatus'
import { useApi } from '../hooks/useApi'
import { api } from '../services/api'
import { FIELD_LABELS, formatField } from '../utils/format'

const KEY_FIELDS = [
  'call_id', 'programme', 'domain', 'opening_date', 'deadline', 'indicative_budget',
  'expected_contribution_per_project', 'indicative_number_of_projects',
] as const

// The API message is written for the agent (it names tools); show users a plain version.
function notFoundMessage(topicId: string, error: string): string {
  const topics = error.match(/Topics of this call: ([^.]+)\./)?.[1]
  if (topics) return `${topicId} is a call, not a topic. Its topics in the catalog: ${topics}.`
  if (/Unknown topic/.test(error)) return `${topicId} is not in the catalog. Browse the available topics in the Funding Explorer.`
  return error
}

export function TopicPage() {
  const topicId = useParams().topicId ?? ''
  const { data: topic, error, loading } = useApi(() => api.getCall(topicId), topicId)

  return (
    <div className="space-y-6">
      <Link to="/explorer" className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900">
        <ArrowLeft className="h-4 w-4" /> Back to Funding Explorer
      </Link>

      {loading && <LoadingState label="Loading topic…" />}
      {error && (
        <ErrorState
          title={/Unknown topic|is a call ID/.test(error) ? 'Topic not found' : undefined}
          message={notFoundMessage(topicId, error)}
        />
      )}
      {topic && (
        <>
          <header className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <p className="font-mono text-xs font-medium text-slate-500">{topic.topic_id}</p>
            <h1 className="mt-1 text-xl font-semibold tracking-tight text-slate-900 sm:text-2xl">{topic.title}</h1>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <TopicStatus opening={topic.opening_date} deadline={topic.deadline} />
              <ActionTypeBadge value={topic.action_type} />
              <PageBadge pages={topic.field_pages.title} document={topic.source_document} />
              <span className="text-xs text-slate-500">Source: {topic.source_document}</span>
            </div>
            <Link
              to={`/compare?ids=${encodeURIComponent(topic.topic_id)}`}
              className="mt-5 inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <GitCompareArrows className="h-4 w-4" /> Compare with other topics
            </Link>
          </header>

          <section aria-labelledby="facts">
            <h2 id="facts" className="mb-3 text-sm font-semibold text-slate-900">Key facts</h2>
            <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {KEY_FIELDS.map((field) => (
                <div key={field} className="rounded-xl border border-slate-200 bg-white p-4">
                  <dt className="text-xs text-slate-500">{FIELD_LABELS[field]}</dt>
                  <dd className="mt-1 flex flex-wrap items-center gap-2 text-sm font-semibold text-slate-900">
                    {formatField(field, topic[field])}
                    <PageBadge pages={topic.field_pages[field]} document={topic.source_document} />
                  </dd>
                </div>
              ))}
            </dl>
          </section>

          <section aria-labelledby="reqs" className="rounded-2xl border border-slate-200 bg-white p-6">
            <h2 id="reqs" className="text-sm font-semibold text-slate-900">Documented requirements</h2>
            <p className="mt-1 text-xs text-slate-500">Conditions as written in the work programme. They are not an eligibility decision.</p>
            <ul className="mt-4 space-y-3">
              {topic.evidence_quotes.filter((e) => e.field === 'requirements').map((e) => (
                <li key={`${e.page}-${e.quote}`} className="flex items-start gap-3 rounded-lg bg-slate-50 p-3 text-sm leading-relaxed text-slate-700">
                  <PageBadge pages={[e.page]} document={topic.source_document} />
                  <span>{e.quote}</span>
                </li>
              ))}
            </ul>
          </section>

          <EligibilitySection key={topic.topic_id} topic={topic} />

          <DocumentsSection topicId={topic.topic_id} />

          <section aria-labelledby="evidence" className="rounded-2xl border border-slate-200 bg-white p-6">
            <h2 id="evidence" className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Quote className="h-4 w-4 text-brand-600" /> Evidence quotes
            </h2>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[36rem] text-left text-sm">
                <thead className="text-xs text-slate-500">
                  <tr><th className="pb-2 font-medium">Field</th><th className="pb-2 font-medium">Page</th><th className="pb-2 font-medium">Verbatim quote</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {topic.evidence_quotes.map((e) => (
                    <tr key={`${e.field}-${e.page}-${e.quote}`} className="align-top">
                      <td className="py-2 pr-4 whitespace-nowrap text-slate-700">{FIELD_LABELS[e.field] ?? e.field}</td>
                      <td className="py-2 pr-4"><PageBadge pages={[e.page]} document={topic.source_document} /></td>
                      <td className="py-2 text-slate-600">“{e.quote}”</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  )
}
