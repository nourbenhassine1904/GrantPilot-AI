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
  question: string
  answer: string
  tool_calls: ToolCall[]
  sources: AgentSource[]
  warnings: {
    unverified_topic_ids: string[]
    missing_page_citation: boolean
    invalid_citations: string[]
  }
  citations: Citation[]
  steps: AgentStep[]
  model_calls: number
  confidence: { level: ConfidenceLevel; reasons: string[]; note: string }
}

export interface HealthResponse {
  status: string
  catalog: boolean
}

/** FastAPI error body: a message, or a list of validation errors (422). */
export interface ApiErrorBody {
  detail: string | { msg: string }[]
}
