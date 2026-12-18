import { CircleCheck, CircleHelp, CircleX, ListChecks, ShieldAlert, ShieldCheck, ShieldQuestion, TriangleAlert } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { ReactNode } from 'react'

import type { AgentSource, AgentStep, AskResponse, Citation, ConfidenceLevel } from '../types/api'
import { FIELD_LABELS } from '../utils/format'
import { groupInvalid, pagesLabel } from '../utils/citations'
import { PageBadge } from './PageBadge'

/** Answer, confidence, evidence table and step trace for one agent response. */
export function AgentAnswer({ response }: { response: AskResponse }) {
  const { warnings } = response
  return (
    <div className="space-y-4 rounded-2xl rounded-tl-sm border border-slate-200 bg-white p-5">
      <ConfidenceBadge level={response.confidence.level} reasons={response.confidence.reasons} note={response.confidence.note} />

      <div className="prose-answer text-sm leading-relaxed text-slate-800">
        <Markdown remarkPlugins={[remarkGfm]}>{response.answer}</Markdown>
      </div>

      {(warnings.missing_page_citation || warnings.unverified_topic_ids.length > 0 || warnings.invalid_citations.length > 0 ||
        warnings.stopped || warnings.unsourced_specifics || warnings.citation_problems.length > 0) && (
        <div className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900" role="note">
          {warnings.stopped && <Warning>Agent stopped because {warnings.stopped}.</Warning>}
          {warnings.unsourced_specifics && <Warning>No evidence supports the specific details in this answer.</Warning>}
          {warnings.citation_problems.map((problem, i) => <Warning key={i}>{problem}</Warning>)}
          {warnings.missing_page_citation && <Warning>The answer cites no PDF page: check each fact against the evidence below.</Warning>}
          {warnings.invalid_citations.length > 0 && (
            <Warning>
              {warnings.invalid_citations.length} cited page(s) not in the returned evidence: {groupInvalid(response.citations).map((g) => `${g.label} ${pagesLabel(g.pages)}`).join('; ')}
              {warnings.invalid_citations.length > 6 && (
                <details className="mt-1"><summary className="cursor-pointer underline">Full list</summary>{warnings.invalid_citations.join(', ')}</details>
              )}
            </Warning>
          )}
          {warnings.unverified_topic_ids.length > 0 && <Warning>Topic IDs not returned by any tool: {warnings.unverified_topic_ids.join(', ')}</Warning>}
        </div>
      )}

      <EvidenceTable sources={response.sources} citations={response.citations} />
      <AgentSteps steps={response.steps} modelCalls={response.model_calls} />
    </div>
  )
}

function Warning({ children }: { children: ReactNode }) {
  return <p className="flex gap-1.5"><TriangleAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />{children}</p>
}

const LEVELS: Record<ConfidenceLevel, { label: string; icon: typeof ShieldCheck; className: string }> = {
  high: { label: 'High confidence', icon: ShieldCheck, className: 'border-emerald-200 bg-emerald-50 text-emerald-800' },
  partial: { label: 'Partial confidence', icon: ShieldAlert, className: 'border-amber-200 bg-amber-50 text-amber-900' },
  insufficient: { label: 'Insufficient evidence', icon: ShieldQuestion, className: 'border-slate-200 bg-slate-50 text-slate-700' },
}

function ConfidenceBadge({ level, reasons, note }: { level: ConfidenceLevel; reasons: string[]; note: string }) {
  const style = LEVELS[level]
  const Icon = style.icon
  return (
    <details className={`rounded-lg border px-3 py-2 text-xs ${style.className}`}>
      <summary className="flex cursor-pointer items-center gap-1.5 font-semibold">
        <Icon className="h-4 w-4" aria-hidden="true" /> {style.label}
        <span className="font-normal opacity-75">· why?</span>
      </summary>
      <ul className="mt-1.5 list-disc space-y-0.5 pl-5">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>
      <p className="mt-1.5 opacity-75">{note}</p>
    </details>
  )
}

type RowStatus = 'cited' | 'not-cited'

/** One row per piece of evidence returned by the tools, with whether the answer cites it. */
function EvidenceTable({ sources, citations }: { sources: AgentSource[]; citations: Citation[] }) {
  const invalid = citations.filter((c) => !c.valid)
  if (!sources.length && !invalid.length) {
    return <p className="text-xs text-slate-500">No evidence returned by the tools: nothing in this answer is verified.</p>
  }
  const status = (s: AgentSource): RowStatus =>
    citations.some((c) => c.valid && (c.ref === s.topic_id || c.ref === s.document) && s.pages.includes(c.page)) ? 'cited' : 'not-cited'
  return (
    <details className="rounded-lg border border-slate-200 text-xs" open={sources.length <= 8}>
      <summary className="cursor-pointer px-3 py-2 font-medium text-slate-700">
        Evidence ({sources.length} item{sources.length === 1 ? '' : 's'} from tool results)
      </summary>
      <div className="overflow-x-auto border-t border-slate-200">
        <table className="w-full min-w-[40rem] text-left">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-3 py-2 font-medium">Information</th>
              <th className="px-3 py-2 font-medium">Value (verbatim)</th>
              <th className="px-3 py-2 font-medium">Source</th>
              <th className="px-3 py-2 font-medium">Page</th>
              <th className="px-3 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 align-top">
            {sources.map((s, i) => (
              <tr key={i}>
                <td className="px-3 py-2 font-medium text-slate-700">{s.field ? FIELD_LABELS[s.field] ?? s.field : 'Topic record'}</td>
                <td className="max-w-md px-3 py-2 text-slate-600">{s.quote ? `“${truncate(s.quote, 220)}”` : '—'}</td>
                <td className="px-3 py-2 text-slate-600"><span className="font-mono">{s.topic_id ?? s.document}</span></td>
                <td className="px-3 py-2"><PageBadge pages={s.pages} document={s.document} /></td>
                <td className="px-3 py-2"><StatusLabel status={status(s)} /></td>
              </tr>
            ))}
            {groupInvalid(invalid).map((g) => (
              <tr key={g.label} className="bg-rose-50/60">
                <td className="px-3 py-2 font-medium text-rose-800">Citation in the answer</td>
                <td className="px-3 py-2 text-rose-800">—</td>
                <td className="px-3 py-2 font-mono text-rose-800">{g.label}</td>
                <td className="px-3 py-2 text-rose-800">{pagesLabel(g.pages)}</td>
                <td className="px-3 py-2"><span className="inline-flex items-center gap-1 text-rose-700"><CircleX className="h-3.5 w-3.5" /> {g.pages.length > 1 ? `${g.pages.length} pages not in evidence` : 'Page not in evidence'}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function StatusLabel({ status }: { status: RowStatus }) {
  return status === 'cited' ? (
    <span className="inline-flex items-center gap-1 text-emerald-700" title="The cited page is in the evidence returned for this source. The wording of the claim is not proven by this check."><CircleCheck className="h-3.5 w-3.5" /> Cited, page in evidence</span>
  ) : (
    <span className="inline-flex items-center gap-1 text-slate-500"><CircleHelp className="h-3.5 w-3.5" /> Returned, not cited</span>
  )
}

const STEP_DOT: Record<AgentStep['status'], string> = { ok: 'bg-brand-500', error: 'bg-rose-500', warning: 'bg-amber-500' }

/** Actions executed by the agent (tools, arguments, results, checks); the model's reasoning is never shown. */
function AgentSteps({ steps, modelCalls }: { steps: AgentStep[]; modelCalls: number }) {
  return (
    <details className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
      <summary className="flex cursor-pointer items-center gap-1.5 font-medium text-slate-700">
        <ListChecks className="h-3.5 w-3.5" /> Agent steps ({steps.length}, {modelCalls} model call{modelCalls === 1 ? '' : 's'})
      </summary>
      <ol className="mt-2 space-y-2 border-l border-slate-200 pl-4">
        {steps.map((step, i) => (
          <li key={i} className="relative">
            <span className={`absolute top-1.5 -left-[21px] h-2 w-2 rounded-full ${STEP_DOT[step.status]}`} aria-hidden="true" />
            <p className="font-medium text-slate-800">
              {step.kind === 'tool' ? <span className="font-mono">{step.label}</span> : step.label}
              {step.status === 'error' && <span className="ml-1.5 text-rose-700">(error)</span>}
            </p>
            {step.arguments && <p className="font-mono text-[11px] text-slate-500">{JSON.stringify(step.arguments)}</p>}
            {step.detail && <p className={step.status === 'error' ? 'text-rose-700' : ''}>{truncate(step.detail, 300)}</p>}
          </li>
        ))}
      </ol>
    </details>
  )
}

function truncate(text: string, max: number) {
  return text.length > max ? `${text.slice(0, max)}…` : text
}
