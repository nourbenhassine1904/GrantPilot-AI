import { useEffect, useState } from 'react'
import { api } from '../services/api'
import type { HealthResponse } from '../types/api'

export type ApiStatus = 'checking' | 'online' | 'no-catalog' | 'offline'

export function modeLabel(h?: HealthResponse) {
  if (h?.generation === 'offline') return 'Replay'
  if (h?.generation === 'live' && h.provider === 'ollama') return 'Ollama Local'
  if (h?.generation === 'live' && h.provider === 'groq') return 'Groq Live'
  return 'Replay only'
}

export function useApiHealth() {
  const [health, setHealth] = useState<HealthResponse>()
  const [status, setStatus] = useState<ApiStatus>('checking')
  useEffect(() => {
    let active = true
    let timer: ReturnType<typeof setTimeout>
    async function check() {
      try {
        const h = await api.health()
        if (!active) return
        setHealth(h)
        setStatus(h.catalog ? 'online' : 'no-catalog')
        timer = setTimeout(check, h.mcp === 'starting' ? 3000 : 30000)
      } catch {
        if (!active) return
        setHealth(undefined)
        setStatus('offline')
        timer = setTimeout(check, 10000)
      }
    }
    void check()
    return () => { active = false; clearTimeout(timer) }
  }, [])
  return { health, status }
}
