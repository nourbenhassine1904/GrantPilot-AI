import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import type { DocumentsResult, EligibilityResult, Proof } from '../types/api'
import { DocumentsList, EligibilityResultView } from './Compliance'

const proof = (page: number, quote: string, verified = true): Proof => ({ document: 'general_annexes.pdf', page, quote, verified })

const eligibility: EligibilityResult = {
  topic_id: 'T-1',
  overall: 'NOT_SATISFIED',
  summary: '1 documented condition(s) are not met by this profile.',
  criteria: [
    { id: 'funding_country', criterion: 'Established in a country eligible for funding', status: 'SATISFIED', justification: 'France is listed as a Member State.', evidence: [proof(11, 'the Member States of the European Union')] },
    { id: 'russia_belarus', criterion: 'Not established in Russia', status: 'NOT_SATISFIED', justification: 'Not eligible in any capacity.', evidence: [proof(10, 'such legal entities are not eligible')] },
    { id: 'consortium', criterion: 'Consortium of three', status: 'INDETERMINATE', justification: 'The supporting text could not be verified.', evidence: [proof(13, 'invented quote', false)] },
  ],
  not_assessed: [{ id: 'capacity_exclusion', criterion: 'Financial and operational capacity', status: 'INDETERMINATE', justification: 'Checked by the granting authority.', evidence: [proof(19, 'C — Financial and operational capacity and exclusion')] }],
  disclaimer: 'This analysis is an indicative pre-check.',
  disclaimer_fr: "Cette analyse est une pré-vérification indicative fondée sur les documents disponibles. Elle ne constitue pas une décision officielle d'éligibilité. Vérifiez les conditions auprès de l'organisme financeur.",
}

const documents: DocumentsResult = {
  topic_id: 'T-1',
  documents: [
    { name: 'Application form, Part B', status: 'MANDATORY', stage: 'submission', requirement: 'Technical description.', page_limit: 45, format: 'PDF', condition: null, evidence: [proof(4, 'the limit ... is 45 pages')] },
    { name: 'Gender equality plan', status: 'CONDITIONAL', stage: 'grant_preparation', requirement: 'In place at grant signature.', page_limit: null, format: null, condition: 'Public bodies only.', evidence: [proof(17, 'gender equality plan')] },
  ],
  missing: ['The list of mandatory annexes and supporting documents (shown only in the submission system).'],
  disclaimer: 'This analysis is an indicative pre-check.',
}

describe('EligibilityResultView', () => {
  const html = renderToStaticMarkup(<EligibilityResultView result={eligibility} />)

  it('shows each criterion with its status, justification, document, page and quote', () => {
    for (const label of ['Satisfied', 'Not satisfied', 'Indeterminate']) expect(html).toContain(label)
    expect(html).toContain('France is listed as a Member State.')
    expect(html).toContain('general_annexes.pdf')
    expect(html).toContain('p. 11')
    expect(html).toContain('“the Member States of the European Union”')
  })

  it('flags unverified quotes and the conditions not assessed', () => {
    expect(html).toContain('Quote not found on this page')
    expect(html).toContain('Conditions not assessed here (1)')
  })

  it('never claims eligibility and always shows the French disclaimer', () => {
    expect(html).toContain('At least one documented condition is not met')
    expect(html).not.toMatch(/(you are|profile is) eligible/i)
    expect(html).toContain('Elle ne constitue pas une décision officielle')
    const ok = renderToStaticMarkup(<EligibilityResultView result={{ ...eligibility, overall: 'SATISFIED' }} />)
    expect(ok).toContain('this is not an eligibility decision')
  })
})

describe('DocumentsList', () => {
  const html = renderToStaticMarkup(<DocumentsList result={documents} />)

  it('groups documents by stage with status, page limit, format and condition', () => {
    expect(html.indexOf('At submission')).toBeLessThan(html.indexOf('At grant preparation'))
    expect(html).toContain('MANDATORY')
    expect(html).toContain('CONDITIONAL')
    expect(html).toContain('45 pages')
    expect(html).toContain('Not specified')
    expect(html).toContain('Public bodies only.')
  })

  it('lists what the documents do not say', () => {
    expect(html).toContain('Not stated in the documents')
    expect(html).toContain('shown only in the submission system')
  })
})

describe('NOT_APPLICABLE (P1)', () => {
  it('is shown as "Not applicable", never as "Satisfied"', () => {
    const na: EligibilityResult = {
      ...eligibility,
      overall: 'SATISFIED',
      criteria: [{ id: 'copernicus_galileo', criterion: 'If satellite data are used: use Copernicus', status: 'NOT_APPLICABLE', justification: 'Not applicable: the project does not use satellite data.', evidence: [proof(191, 'Copernicus')] }],
    }
    const html = renderToStaticMarkup(<EligibilityResultView result={na} />)
    const item = html.slice(html.indexOf('If satellite data'))
    expect(item).toContain('Not applicable')
    expect(item.slice(0, item.indexOf('</li>'))).not.toMatch(/Satisfied/)
    expect(html).toContain('Every applicable assessed condition is met')
  })
})
