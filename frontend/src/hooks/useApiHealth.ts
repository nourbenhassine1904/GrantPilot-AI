import { useEffect, useState } from 'react'

import { api } from '../services/api'

export type ApiStatus = 'checking' | 'online' | 'no-catalog' | 'offline'

/** Real backend status from GET /health (no simulated value). */
export function useApiHealth(): ApiStatus {
  const [status, setStatus] = useState<ApiStatus>('checking')

  useEffect(() => {
    let active = true
    api
      .health()
      .then((h) => active && setStatus(h.catalog ? 'online' : 'no-catalog'))
      .catch(() => active && setStatus('offline'))
    return () => {
      active = false
    }
  }, [])

  return status
}
