import axios, { AxiosError } from 'axios'

import { config } from '../config'
import type {
  ApiErrorBody,
  AskResponse,
  CallRecord,
  CompareResponse,
  CountryLists,
  DocumentsResult,
  EligibilityProfile,
  EligibilityResult,
  HealthResponse,
  ReplayScenarios,
  SearchFilters,
  SearchResponse,
} from '../types/api'

/** Shared HTTP client. Thin wrappers only: all business logic stays in the FastAPI backend. */
export const http = axios.create({
  baseURL: config.apiBaseUrl,
  timeout: config.apiTimeoutMs,
  headers: { 'Content-Type': 'application/json' },
})

export const api = {
  health: () => http.get<HealthResponse>('/health').then((r) => r.data),
  searchCalls: (filters: SearchFilters = {}) =>
    http.get<SearchResponse>('/calls', { params: filters }).then((r) => r.data),
  getCall: (topicId: string) =>
    http.get<CallRecord>(`/calls/${encodeURIComponent(topicId)}`).then((r) => r.data),
  compareCalls: (topicIds: string[]) =>
    http.post<CompareResponse>('/calls/compare', { topic_ids: topicIds }).then((r) => r.data),
  requiredDocuments: (topicId: string) =>
    http.get<DocumentsResult>(`/calls/${encodeURIComponent(topicId)}/documents`).then((r) => r.data),
  checkEligibility: (topicId: string, profile: EligibilityProfile) =>
    http.post<EligibilityResult>(`/calls/${encodeURIComponent(topicId)}/eligibility`, profile).then((r) => r.data),
  eligibilityCountries: () => http.get<CountryLists>('/eligibility/countries').then((r) => r.data),
  replayScenarios: () => http.get<ReplayScenarios>('/replay/scenarios').then((r) => r.data),
  replay: (id?: string) => http.post<AskResponse>('/replay', id ? { id } : undefined).then((r) => r.data),
  ask: (question: string, timeout = 180) => http.post<AskResponse>('/ask', { question }, { timeout: (timeout * 6 + 30) * 1000 }).then((r) => r.data),
}

/** Human-readable message for any API failure (backend detail when available). */
export function apiErrorMessage(error: unknown): string {
  if (error instanceof AxiosError) {
    const detail = (error.response?.data as ApiErrorBody | undefined)?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) return detail.map((d) => d.msg).join('; ')
    if (error.code === 'ECONNABORTED') return 'Request timed out. Check the local service before retrying.'
    if (!error.response) return `Backend unreachable at ${config.apiBaseUrl}`
    return `Request failed (${error.response.status})`
  }
  return error instanceof Error ? error.message : 'Unknown error'
}
