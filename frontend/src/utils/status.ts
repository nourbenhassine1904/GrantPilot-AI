/**
 * Call status computed from the catalog's opening and deadline dates (display only).
 * Day-level approximation: the work programme sets deadlines at 17:00 Brussels time.
 */
export type CallStatus = 'open' | 'upcoming' | 'closed' | 'unknown'

/** Today's date as YYYY-MM-DD in the viewer's time zone. */
export function todayIso(now: Date = new Date()): string {
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 10)
}

// shortcut: computed once at load (keeps renders pure); a page left open past midnight keeps yesterday's date.
export const TODAY = todayIso()

export function callStatus(opening: string | null, deadline: string | null, today: string = TODAY): CallStatus {
  if (deadline && today > deadline) return 'closed'
  if (opening && today < opening) return 'upcoming'
  if (opening && deadline) return 'open'
  return 'unknown'
}

/** Short human detail for a status, from the relevant date. */
export function statusDetail(status: CallStatus, days: { toOpening?: number; toDeadline?: number }): string | undefined {
  if (status === 'open' && days.toDeadline !== undefined) {
    return days.toDeadline === 0 ? 'closes today' : `closes in ${days.toDeadline} day${days.toDeadline === 1 ? '' : 's'}`
  }
  if (status === 'upcoming' && days.toOpening !== undefined) {
    return `opens in ${days.toOpening} day${days.toOpening === 1 ? '' : 's'}`
  }
  return undefined
}

/** Whole days from `today` to `iso` (negative when past). */
export function daysUntil(iso: string, today: string = TODAY): number {
  return Math.round((Date.parse(`${iso}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 86_400_000)
}
