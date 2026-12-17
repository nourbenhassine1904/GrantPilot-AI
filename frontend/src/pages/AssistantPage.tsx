import { Bot, CircleAlert, LoaderCircle, SendHorizontal, User } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'

import { AgentAnswer } from '../components/AgentAnswer'
import { PageHeader } from '../components/PageHeader'
import { useApi } from '../hooks/useApi'
import { api, apiErrorMessage } from '../services/api'
import type { AskResponse } from '../types/api'

const SUGGESTIONS = [
  'Which topics close before 2027?',
  'When does call HORIZON-CL5-2027-02 open?',
  'What are the requirements of HORIZON-CL5-2027-02-D3-24?',
  'Compare the TRL of HORIZON-CL5-2026-09-D4-01 and HORIZON-CL5-2027-02-D3-24.',
]

interface Turn {
  question: string
  response?: AskResponse
  error?: string
}

export function AssistantPage() {
  const health = useApi(api.health, 'generation')
  const [turns, setTurns] = useState<Turn[]>([])
  const [question, setQuestion] = useState('')
  const [pending, setPending] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    // Block body on purpose: recent Chrome returns a Promise here, which React would treat as a cleanup.
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns, pending])

  async function ask(text: string) {
    const trimmed = text.trim()
    if (!trimmed || pending) return
    setQuestion('')
    setPending(true)
    setTurns((t) => [...t, { question: trimmed }])
    try {
      const response = await api.ask(trimmed)
      setTurns((t) => t.map((turn, i) => (i === t.length - 1 ? { ...turn, response } : turn)))
    } catch (error) {
      setTurns((t) => t.map((turn, i) => (i === t.length - 1 ? { ...turn, error: apiErrorMessage(error) } : turn)))
    } finally {
      setPending(false)
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    void ask(question)
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void ask(question)
    }
  }

  if (health.loading) return <p role="status">Checking assistant mode…</p>
  if (health.error) return <p role="alert">{health.error}</p>
  if (health.data?.generation === 'offline') {
    return (
      <PageHeader
        eyebrow="AI Assistant · Offline mode"
        title="Live generation is disabled"
        description="You can still browse funding topics, compare calls and check eligibility. The terminal replay uses recorded model responses and runs the local tools again."
      />
    )
  }

  return (
    <div className="flex min-h-[calc(100vh-8rem)] flex-col gap-6">
      <PageHeader
        eyebrow={health.data?.generation === 'live' ? 'AI Assistant · Live via Groq' : 'AI Assistant'}
        title="Ask GrantPilot"
        description="The agent searches the catalog with its tools and answers with page citations. Sources below each answer come from the tool results, not from the model's text."
      />

      <div className="flex-1 space-y-6">
        {turns.length === 0 && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6">
            <p className="text-sm font-semibold text-slate-900">Try a question</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" onClick={() => void ask(s)} className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-left text-sm text-slate-700 hover:border-brand-200 hover:bg-brand-50">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn, index) => (
          <div key={index} className="space-y-3">
            <div className="flex justify-end gap-3">
              <p className="max-w-[85%] rounded-2xl rounded-tr-sm bg-navy-900 px-4 py-2.5 text-sm text-white">{turn.question}</p>
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-600"><User className="h-4 w-4" /></span>
            </div>
            <div className="flex gap-3">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-600 text-white"><Bot className="h-4 w-4" /></span>
              <div className="min-w-0 flex-1">
                {!turn.response && !turn.error && (
                  <p className="inline-flex items-center gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600" role="status">
                    <LoaderCircle className="h-4 w-4 animate-spin text-brand-600" /> Consulting the catalog… this can take up to a minute.
                  </p>
                )}
                {turn.error && (
                  <p className="flex items-start gap-2 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800" role="alert">
                    <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" /> {turn.error}
                  </p>
                )}
                {turn.response && <AgentAnswer response={turn.response} />}
              </div>
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <form onSubmit={onSubmit} className="sticky bottom-4 flex items-end gap-2 rounded-2xl border border-slate-200 bg-white p-2 shadow-lg">
        <label htmlFor="question" className="sr-only">Your question</label>
        <textarea
          id="question"
          rows={1}
          value={question}
          maxLength={2000}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Ask about deadlines, budgets, requirements… (Enter to send)"
          className="max-h-40 min-h-10 flex-1 resize-y rounded-xl px-3 py-2 text-sm focus:outline-none"
        />
        <button type="submit" disabled={pending || !question.trim()} className="inline-flex h-10 items-center gap-2 rounded-xl bg-brand-600 px-4 text-sm font-medium text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300">
          <SendHorizontal className="h-4 w-4" /> <span className="hidden sm:inline">Send</span>
        </button>
      </form>
    </div>
  )
}
