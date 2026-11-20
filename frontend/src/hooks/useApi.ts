import { useEffect, useState } from 'react'

import { apiErrorMessage } from '../services/api'

export interface ApiState<T> {
  data?: T
  error?: string
  loading: boolean
}

/**
 * Run `fetcher` whenever `key` changes; ignores responses that arrive after a newer request.
 * Pass `fetcher = null` to skip the request (e.g. not enough input yet).
 */
export function useApi<T>(fetcher: (() => Promise<T>) | null, key: string): ApiState<T> {
  const [state, setState] = useState<ApiState<T>>({ loading: fetcher !== null })

  useEffect(() => {
    if (!fetcher) {
      setState({ loading: false })
      return
    }
    let active = true
    setState((previous) => ({ data: previous.data, loading: true }))
    fetcher()
      .then((data) => active && setState({ data, loading: false }))
      .catch((error: unknown) => active && setState({ error: apiErrorMessage(error), loading: false }))
    return () => {
      active = false
    }
    // `key` identifies the request; the fetcher closure is recreated on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  return state
}
