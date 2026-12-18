import type { Citation } from '../types/api'

/** Invalid citations grouped per cited source (alias kept visible), pages sorted and de-duplicated. */
export function groupInvalid(citations: Citation[]): { label: string; pages: number[] }[] {
  const groups = new Map<string, Set<number>>()
  for (const c of citations.filter((x) => !x.valid)) {
    const label = c.cited_as ? `“${c.cited_as}” → ${c.ref}` : c.ref
    groups.set(label, (groups.get(label) ?? new Set()).add(c.page))
  }
  return [...groups].map(([label, pages]) => ({ label, pages: [...pages].sort((a, b) => a - b) }))
}

/** [110, 111, 112, 150] -> "pp. 110–112, 150"; consecutive pages become one range. */
export function pagesLabel(pages: number[]): string {
  const parts: string[] = []
  for (let i = 0; i < pages.length; i++) {
    let j = i
    while (j + 1 < pages.length && pages[j + 1] === pages[j] + 1) j++
    parts.push(j > i ? `${pages[i]}–${pages[j]}` : `${pages[i]}`)
    i = j
  }
  return `${pages.length > 1 ? 'pp.' : 'p.'} ${parts.join(', ')}`
}
