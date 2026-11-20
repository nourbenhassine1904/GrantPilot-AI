import { callStatus, daysUntil, statusDetail } from '../utils/status'
import { CallStatusBadge } from './CallStatusBadge'

/** Open / upcoming / closed badge for a topic, from its catalog dates. */
export function TopicStatus({ opening, deadline }: { opening: string | null; deadline: string | null }) {
  const status = callStatus(opening, deadline)
  const detail = statusDetail(status, {
    toOpening: opening ? daysUntil(opening) : undefined,
    toDeadline: deadline ? daysUntil(deadline) : undefined,
  })
  return <CallStatusBadge status={status} detail={detail} />
}
