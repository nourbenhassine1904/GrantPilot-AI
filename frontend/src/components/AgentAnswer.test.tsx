import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'

import type { AskResponse } from '../types/api'
import { groupInvalid, pagesLabel } from '../utils/citations'
import { AgentAnswer } from './AgentAnswer'

const response: AskResponse = {
  question: 'Budget?', answer: 'See evidence.', tool_calls: [], sources: [], citations: [], steps: [], model_calls: 1,
  confidence: { level: 'insufficient', reasons: [], note: '' },
  warnings: {
    unverified_topic_ids: [], invalid_citations: [], missing_page_citation: false,
    stopped: null, unsourced_specifics: false, citation_problems: [],
  },
}

it.each<[Partial<AskResponse['warnings']>, string]>([
  [{ stopped: 'step limit reached' }, 'step limit reached'],
  [{ unsourced_specifics: true }, 'No evidence supports'],
  [{ citation_problems: ['Page unavailable'] }, 'Page unavailable'],
])('shows each evidence warning independently (%s)', (flag, text) => {
  const warnings = { ...response.warnings, ...flag }
  const html = renderToStaticMarkup(<AgentAnswer response={{ ...response, warnings }} />)
  expect(html).toContain('role="note"')
  expect(html).toContain(text)
})

it('shows an informal citation next to the document it was resolved to, as not in evidence', () => {
  const citations = [{ ref: 'general_annexes.pdf', page: 172, valid: false, cited_as: 'General Annex B' }]
  const html = renderToStaticMarkup(<AgentAnswer response={{ ...response, citations }} />)
  expect(html).toContain('“General Annex B” → general_annexes.pdf')
  expect(html).toContain('Page not in evidence')
})

it('groups many invalid pages into ranges without hiding or validating any of them (mul-02 replay)', () => {
  const pages = Array.from({ length: 62 }, (_, i) => 110 + i)
  const citations = [
    { ref: 'cluster5.pdf', page: 109, valid: true },
    ...pages.map((page) => ({ ref: 'cluster5.pdf', page, valid: false })),
  ]
  expect(groupInvalid(citations)).toEqual([{ label: 'cluster5.pdf', pages }])
  expect(pagesLabel([110, 111, 112, 150])).toBe('pp. 110–112, 150')
  const warnings = { ...response.warnings, invalid_citations: pages.map((p) => `cluster5.pdf p.${p}`) }
  const html = renderToStaticMarkup(<AgentAnswer response={{ ...response, citations, warnings }} />)
  expect(html).toContain('62 cited page(s) not in the returned evidence: cluster5.pdf pp. 110–171')
  expect(html).toContain('62 pages not in evidence')
  expect(html).toContain('cluster5.pdf p.171') // full list still available
})
