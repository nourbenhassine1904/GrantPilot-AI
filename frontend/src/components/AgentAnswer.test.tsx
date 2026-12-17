import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it } from 'vitest'

import type { AskResponse } from '../types/api'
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
