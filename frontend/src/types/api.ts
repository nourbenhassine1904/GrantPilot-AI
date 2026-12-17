/** Shapes of the GrantPilot FastAPI responses (src/grantpilot/api.py). Dates are ISO strings. */

export type FieldPages = Record<string, number[]>

export interface Evidence {
  field: string
  page: number
  quote: string
}

/** One topic as returned by GET /calls (without requirements and evidence quotes). */
export interface CallSummary {
  topic_id: string
  call_id: string | null
  title: string | null
  programme: string | null
  domain: string | null
  action_type: string | null
  opening_date: string | null
  deadline: string | null
  /** Total indicative budget of the topic, in EUR million (not per project). */
  indicative_budget: number | null
  /** Indicative ("around") EU contribution per project, in EUR million. */
  expected_contribution_per_project: number | null
  indicative_number_of_projects: number | null
  source_document: string
  source_url: string | null
  source_pages: number[]
  field_pages: FieldPages
}

/** GET /calls/{topic_id}: full record with verbatim evidence. */
export interface CallRecord extends CallSummary {
  requirements: string[]
  evidence_quotes: Evidence[]
}

export interface SearchFilters {
  keyword?: string
  programme?: string
  domain?: string
  action_type?: string
  deadline_from?: string
  deadline_to?: string
}

export interface SearchResponse {
  count: number
  results: CallSummary[]
}

/** POST /calls/compare: field -> {topic_id: value}, plus field_pages per topic. */
export type CompareResponse = Record<string, Record<string, unknown>> & {
  field_pages: Record<string, FieldPages>
}

export interface ToolCall {
  tool: string
  arguments: Record<string, unknown>
  error: string | null
  summary: string
}

/** One action of the agent run (never the model's reasoning). */
export interface AgentStep {
  kind: 'question' | 'model' | 'tool' | 'check'
  label: string
  detail: string | null
  arguments?: Record<string, unknown>
  status: 'ok' | 'error' | 'warning'
}

/** A "(ref, p. N)" citation found in the answer; valid when N is in that ref's returned evidence. */
export interface Citation {
  ref: string
  page: number
  valid: boolean
  /** Informal name the answer used (e.g. "Cluster 5"), resolved without ambiguity to `ref`. */
  cited_as?: string
}

/** Where recorded model turns come from: shown with every replayed answer. */
export interface Recording {
  model: string
  provider: string
  recorded_utc: string
  archive: string
}

export interface ReplayScenario {
  id: string
  question: string
  model_turns: number
}

export interface ReplayScenarios {
  recording: Recording
  scenarios: ReplayScenario[]
}

export type ConfidenceLevel = 'high' | 'partial' | 'insufficient'

export interface AgentSource {
  /** null for document passages (search_documents). */
  topic_id: string | null
  document: string
  pages: number[]
  field?: string
  quote?: string
}

export interface AskResponse {
  generation?: 'replay'
  scenario?: string
  recording?: Recording
  question: string
  answer: string
  tool_calls: ToolCall[]
  sources: AgentSource[]
  warnings: {
    unverified_topic_ids: string[]
    missing_page_citation: boolean
    invalid_citations: string[]
    citation_problems: string[]
    stopped: string | null
    unsourced_specifics: boolean
  }
  citations: Citation[]
  steps: AgentStep[]
  model_calls: number
  confidence: { level: ConfidenceLevel; reasons: string[]; note: string }
}

export interface HealthResponse {
  status: string
  catalog: boolean
  generation?: 'offline' | 'live'
  provider?: 'ollama' | 'groq'
  model?: string
  timeout_s?: number
  mcp?: string
}

/** FastAPI error body: a message, or a list of validation errors (422). */
export interface ApiErrorBody {
  detail: string | { msg: string }[]
}

/** A verbatim quote re-checked on its PDF page by the backend (src/grantpilot/compliance.py). */
export interface Proof {
  document: string
  page: number
  quote: string
  verified: boolean
}

/** NOT_APPLICABLE: the rule does not concern the profile; never a satisfied condition. */
export type CriterionStatus = 'SATISFIED' | 'NOT_SATISFIED' | 'INDETERMINATE' | 'NOT_APPLICABLE'
export type OverallStatus = Exclude<CriterionStatus, 'NOT_APPLICABLE'>

export interface Criterion {
  id: string
  criterion: string
  status: CriterionStatus
  justification: string
  evidence: Proof[]
}

export type OrgType =
  | 'public_body' | 'research_organisation' | 'higher_education' | 'private_for_profit' | 'ngo'
  | 'international_organisation' | 'other'

/** POST /calls/{topic_id}/eligibility body: every field optional (omitted -> INDETERMINATE). */
export interface EligibilityProfile {
  country?: string
  organisation_type?: OrgType
  has_gender_equality_plan?: boolean
  controlled_by_china?: boolean
  uses_satellite_data?: boolean
  consortium_countries?: string[]
}

export interface EligibilityResult {
  topic_id: string
  overall: OverallStatus
  summary: string
  criteria: Criterion[]
  not_assessed: Criterion[]
  disclaimer: string
  disclaimer_fr: string
}

export interface RequiredDocument {
  name: string
  status: 'MANDATORY' | 'CONDITIONAL' | 'OPTIONAL' | 'UNDETERMINED'
  stage: 'submission' | 'grant_preparation'
  requirement: string
  page_limit: number | null
  format: string | null
  condition: string | null
  evidence: Proof[]
}

/** GET /calls/{topic_id}/documents */
export interface DocumentsResult {
  topic_id: string
  documents: RequiredDocument[]
  /** What the documents do not say. */
  missing: string[]
  disclaimer: string
}

/** GET /eligibility/countries: list name -> countries, with the verified General Annexes quote. */
export type CountryLists = Record<string, { countries: string[]; evidence: Proof }>
