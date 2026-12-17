import { CircleCheck, CircleHelp, CircleMinus, CircleX, ShieldAlert, TriangleAlert } from 'lucide-react'
import { useState, type FormEvent } from 'react'

import { useApi } from '../hooks/useApi'
import { api, apiErrorMessage } from '../services/api'
import type {
  CallRecord, Criterion, CriterionStatus, DocumentsResult, EligibilityProfile, EligibilityResult, OrgType, OverallStatus,
  Proof,
  RequiredDocument,
} from '../types/api'
import { PageBadge } from './PageBadge'
import { ErrorState, LoadingState } from './States'

const STATUS: Record<CriterionStatus, { label: string; className: string; Icon: typeof CircleCheck }> = {
  SATISFIED: { label: 'Satisfied', className: 'bg-emerald-50 text-emerald-800 ring-emerald-200', Icon: CircleCheck },
  NOT_SATISFIED: { label: 'Not satisfied', className: 'bg-rose-50 text-rose-800 ring-rose-200', Icon: CircleX },
  INDETERMINATE: { label: 'Indeterminate', className: 'bg-amber-50 text-amber-800 ring-amber-200', Icon: CircleHelp },
  NOT_APPLICABLE: { label: 'Not applicable', className: 'bg-slate-100 text-slate-700 ring-slate-300', Icon: CircleMinus },
}

// Never "eligible": an all-satisfied result only covers the criteria the documents let us assess.
const OVERALL: Record<OverallStatus, string> = {
  SATISFIED: 'Every applicable assessed condition is met — this is not an eligibility decision',
  NOT_SATISFIED: 'At least one documented condition is not met',
  INDETERMINATE: 'Incomplete assessment',
}

const DOC_STATUS: Record<RequiredDocument['status'], string> = {
  MANDATORY: 'bg-brand-50 text-brand-700 ring-brand-100',
  CONDITIONAL: 'bg-amber-50 text-amber-800 ring-amber-200',
  OPTIONAL: 'bg-slate-100 text-slate-700 ring-slate-200',
  UNDETERMINED: 'bg-slate-50 text-slate-500 ring-slate-200',
}

const ORG_TYPES: [OrgType, string][] = [
  ['public_body', 'Public body'], ['research_organisation', 'Research organisation'],
  ['higher_education', 'Higher education establishment'], ['private_for_profit', 'Private for-profit (incl. SME)'],
  ['ngo', 'Non-profit / NGO'], ['international_organisation', 'International organisation'], ['other', 'Other'],
]
const GEP_TYPES = new Set<OrgType>(['public_body', 'research_organisation', 'higher_education'])

export function CriterionBadge({ status }: { status: CriterionStatus }) {
  const { label, className, Icon } = STATUS[status]
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ring-1 ${className}`}>
      <Icon className="h-3.5 w-3.5" aria-hidden="true" /> {label}
    </span>
  )
}

export function Disclaimer({ fr, en }: { fr?: string; en: string }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900" role="note">
      <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div>
        {fr && <p className="font-medium">{fr}</p>}
        <p className={fr ? 'mt-1 text-xs' : ''}>{en}</p>
      </div>
    </div>
  )
}

export function ProofList({ evidence }: { evidence: Proof[] }) {
  return (
    <ul className="mt-2 space-y-2">
      {evidence.map((p) => (
        <li key={`${p.document}-${p.page}-${p.quote}`} className="rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <span className="font-medium text-slate-700">{p.document}</span>
            <PageBadge pages={[p.page]} document={p.document} />
            {p.verified
              ? <span className="text-emerald-700">Quote verified on this page</span>
              : <span className="inline-flex items-center gap-1 text-rose-700"><TriangleAlert className="h-3 w-3" /> Quote not found on this page</span>}
          </div>
          “{p.quote}”
        </li>
      ))}
    </ul>
  )
}

function CriterionItem({ c }: { c: Criterion }) {
  return (
    <li className="rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-slate-900">{c.criterion}</p>
        <CriterionBadge status={c.status} />
      </div>
      <p className="mt-1 text-sm text-slate-700">{c.justification}</p>
      <ProofList evidence={c.evidence} />
    </li>
  )
}

export function EligibilityResultView({ result }: { result: EligibilityResult }) {
  return (
    <div className="space-y-4" data-testid="eligibility-result">
      <div className="flex flex-wrap items-center gap-3">
        <CriterionBadge status={result.overall} />
        <p className="text-sm font-semibold text-slate-900">{OVERALL[result.overall]}</p>
      </div>
      <p className="text-sm text-slate-700">{result.summary}</p>
      <ul className="space-y-3">{result.criteria.map((c) => <CriterionItem key={c.id} c={c} />)}</ul>
      {result.not_assessed.length > 0 && (
        <details className="rounded-xl border border-dashed border-slate-300 p-4">
          <summary className="cursor-pointer text-sm font-semibold text-slate-900">
            Conditions not assessed here ({result.not_assessed.length})
          </summary>
          <ul className="mt-3 space-y-3">{result.not_assessed.map((c) => <CriterionItem key={c.id} c={c} />)}</ul>
        </details>
      )}
      <Disclaimer fr={result.disclaimer_fr} en={result.disclaimer} />
    </div>
  )
}

export function DocumentsList({ result }: { result: DocumentsResult }) {
  const stages = [['submission', 'At submission'], ['grant_preparation', 'At grant preparation']] as const
  return (
    <div className="space-y-5" data-testid="documents-result">
      {stages.map(([stage, title]) => (
        <div key={stage}>
          <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">{title}</h3>
          <ul className="space-y-3">
            {result.documents.filter((d) => d.stage === stage).map((d) => (
              <li key={d.name} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-slate-900">{d.name}</p>
                  <span className={`rounded-md px-2 py-0.5 text-xs font-medium ring-1 ${DOC_STATUS[d.status]}`}>{d.status}</span>
                </div>
                <p className="mt-1 text-sm text-slate-700">{d.requirement}</p>
                <dl className="mt-2 grid gap-x-4 gap-y-1 text-xs text-slate-600 sm:grid-cols-[auto_1fr]">
                  <dt className="font-medium">Page limit</dt>
                  <dd>{d.page_limit != null ? `${d.page_limit} pages` : 'Not specified'}</dd>
                  {d.format && <><dt className="font-medium">Format</dt><dd>{d.format}</dd></>}
                  {d.condition && <><dt className="font-medium">Condition</dt><dd>{d.condition}</dd></>}
                </dl>
                <ProofList evidence={d.evidence} />
              </li>
            ))}
          </ul>
        </div>
      ))}
      {result.missing.length > 0 && (
        <div className="rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-700">
          <p className="font-semibold text-slate-900">Not stated in the documents</p>
          <ul className="mt-1 list-disc pl-5">{result.missing.map((m) => <li key={m}>{m}</li>)}</ul>
        </div>
      )}
      <Disclaimer en={result.disclaimer} />
    </div>
  )
}

export function DocumentsSection({ topicId }: { topicId: string }) {
  const { data, error, loading } = useApi(() => api.requiredDocuments(topicId), topicId)
  return (
    <section aria-labelledby="docs" className="rounded-2xl border border-slate-200 bg-white p-6">
      <h2 id="docs" className="text-sm font-semibold text-slate-900">Documents to prepare</h2>
      <p className="mt-1 mb-4 text-xs text-slate-500">Only documents the General Annexes or the topic conditions name; every quote is re-checked on its page.</p>
      {loading && <LoadingState label="Loading documents…" />}
      {error && <ErrorState message={error} />}
      {data && <DocumentsList result={data} />}
    </section>
  )
}

type TriState = '' | 'yes' | 'no'
const toBool = (v: TriState) => (v === '' ? undefined : v === 'yes')

function YesNo({ label, value, onChange }: { label: string; value: TriState; onChange: (v: TriState) => void }) {
  return (
    <label className="block text-sm text-slate-700">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value as TriState)} className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
        <option value="">Not specified</option><option value="yes">Yes</option><option value="no">No</option>
      </select>
    </label>
  )
}

/** Profile form: only the questions the documented criteria of this topic need. */
export function EligibilitySection({ topic }: { topic: CallRecord }) {
  const countries = useApi(() => api.eligibilityCountries(), 'countries')
  const [country, setCountry] = useState('')
  const [orgType, setOrgType] = useState<OrgType | ''>('')
  const [gep, setGep] = useState<TriState>('')
  const [china, setChina] = useState<TriState>('')
  const [satellite, setSatellite] = useState<TriState>('')
  const [partners, setPartners] = useState('')
  const [result, setResult] = useState<EligibilityResult>()
  const [error, setError] = useState<string>()
  const [busy, setBusy] = useState(false)
  // Same triggers as the backend criteria (compliance.py): asked only when the topic text states them.
  const asksChina = topic.requirements.some((r) => r.includes('controlled by China'))
  const asksSatellite = topic.requirements.some((r) => r.includes('Copernicus'))
  const allCountries = [...new Set(Object.values(countries.data ?? {}).flatMap((l) => l.countries))].sort()

  async function submit(event: FormEvent) {
    event.preventDefault()
    const profile: EligibilityProfile = {
      country: country.trim() || undefined,
      organisation_type: orgType || undefined,
      has_gender_equality_plan: orgType && GEP_TYPES.has(orgType) ? toBool(gep) : undefined,
      controlled_by_china: asksChina ? toBool(china) : undefined,
      uses_satellite_data: asksSatellite ? toBool(satellite) : undefined,
      consortium_countries: partners.trim() ? partners.split(',').map((c) => c.trim()).filter(Boolean) : undefined,
    }
    setBusy(true)
    setResult(undefined)
    setError(undefined)
    try {
      setResult(await api.checkEligibility(topic.topic_id, profile))
    } catch (e) {
      setError(apiErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const input = 'mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm'
  return (
    <section aria-labelledby="elig" className="rounded-2xl border border-slate-200 bg-white p-6">
      <h2 id="elig" className="text-sm font-semibold text-slate-900">Eligibility pre-check</h2>
      <p className="mt-1 text-xs text-slate-500">All fields are optional; anything left unspecified makes the related condition indeterminate.</p>
      <form onSubmit={submit} onChange={() => { setResult(undefined); setError(undefined) }}>
        <fieldset disabled={busy} className="mt-4 grid min-w-0 gap-4 sm:grid-cols-2">
        <label className="block text-sm text-slate-700">
          Country of establishment
          <input list="elig-countries" value={country} onChange={(e) => setCountry(e.target.value)} maxLength={100} className={input} placeholder="e.g. France" />
          <datalist id="elig-countries">{allCountries.map((c) => <option key={c} value={c} />)}</datalist>
        </label>
        <label className="block text-sm text-slate-700">
          Organisation type
          <select value={orgType} onChange={(e) => setOrgType(e.target.value as OrgType | '')} className={input}>
            <option value="">Not specified</option>
            {ORG_TYPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        {orgType && GEP_TYPES.has(orgType) && <YesNo label="Gender equality plan in place?" value={gep} onChange={setGep} />}
        {asksChina && <YesNo label="Controlled by China or by an entity established in China?" value={china} onChange={setChina} />}
        {asksSatellite && <YesNo label="Does the project use satellite data (earth observation, positioning, timing)?" value={satellite} onChange={setSatellite} />}
        <label className="block text-sm text-slate-700 sm:col-span-2">
          Countries of the consortium's independent beneficiaries (yours included), comma-separated
          <input value={partners} onChange={(e) => setPartners(e.target.value)} className={input} placeholder="e.g. France, Germany, Norway" />
        </label>
        <div className="sm:col-span-2">
          <button type="submit" disabled={busy} className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-60">
            {busy ? 'Checking…' : 'Run pre-check'}
          </button>
        </div>
        </fieldset>
      </form>
      <div className="mt-6">
        {error && <ErrorState message={error} />}
        {result && <EligibilityResultView result={result} />}
      </div>
    </section>
  )
}
