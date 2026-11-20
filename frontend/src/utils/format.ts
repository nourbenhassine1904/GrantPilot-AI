/** Display formatting only (no business rules): values come from the API as-is. */

// Fixed abbreviations, as written in the work programme ("15 Sep 2026"); Intl may print "Sept".
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** ISO date "2026-09-15" -> "15 Sep 2026"; null -> "Not found". */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return 'Not found'
  const [year, month, day] = iso.split('-')
  return `${day} ${MONTHS[Number(month) - 1]} ${year}`
}

/** Total indicative budget (EUR million) -> "EUR 15.75 M". */
export function formatBudget(million: number | null | undefined): string {
  return million == null ? 'Not found' : `EUR ${million.toFixed(2)} M`
}

export function formatPages(pages: number[] | undefined): string {
  if (!pages?.length) return ''
  return `${pages.length > 1 ? 'pp.' : 'p.'} ${pages.join(', ')}`
}

export const FIELD_LABELS: Record<string, string> = {
  call_id: 'Call',
  title: 'Title',
  programme: 'Programme',
  domain: 'Destination',
  action_type: 'Type of action',
  opening_date: 'Opening',
  deadline: 'Deadline',
  indicative_budget: 'Total indicative budget',
  expected_contribution_per_project: 'EU contribution per project',
  indicative_number_of_projects: 'Projects expected',
  requirements: 'Requirements',
  source_document: 'Source document',
  source_url: 'Source URL',
  source_pages: 'Source pages',
}

/** Render one catalog field for humans; dates and budgets get their dedicated format. */
export function formatField(field: string, value: unknown): string {
  if (value == null || value === '') return 'Not found'
  if (field === 'opening_date' || field === 'deadline') return formatDate(value as string)
  if (field === 'indicative_budget') return formatBudget(value as number)
  if (field === 'expected_contribution_per_project') return `around ${formatBudget(value as number)}`
  if (Array.isArray(value)) return value.length ? value.join(', ') : 'None'
  return String(value)
}
