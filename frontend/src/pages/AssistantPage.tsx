import { Bot, CircleAlert, Cpu, History, LoaderCircle, PlayCircle, SendHorizontal, Sparkles, Terminal, User } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'

import { AgentAnswer } from '../components/AgentAnswer'
import { PageHeader } from '../components/PageHeader'
import { useApi } from '../hooks/useApi'
import { api, apiErrorMessage } from '../services/api'
import type { AskResponse, Recording } from '../types/api'
import { modeOf, type Mode } from '../utils/mode'

const SUGGESTIONS = [
  'Which topics close before 2027?',
  'When does call HORIZON-CL5-2027-02 open?',
  'What are the requirements of HORIZON-CL5-2027-02-D3-24?',
  'Compare the TRL of HORIZON-CL5-2026-09-D4-01 and HORIZON-CL5-2027-02-D3-24.',
]

interface Turn {
  question: string
  replay?: string // scenario id when the model turns are recorded
  response?: AskResponse
  error?: string
}


export function AssistantPage() {
  const health = useApi(api.health, 'generation')
  const scenarios = useApi(api.replayScenarios, 'scenarios')
  const [turns, setTurns] = useState<Turn[]>([])
  const [question, setQuestion] = useState('')
  const [pending, setPending] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)
  const mode = modeOf(health.data)

  useEffect(() => {
    // Block body on purpose: recent Chrome returns a Promise here, which React would treat as a cleanup.
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns, pending])

  async function run(turn: Turn, request: () => Promise<AskResponse>) {
    if (pending) return
    setPending(true)
    setTurns((t) => [...t, turn])
    const update = (patch: Partial<Turn>) => setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, ...patch } : x)))
    try {
      update({ response: await request() })
    } catch (error) {
      update({ error: apiErrorMessage(error) })
    } finally {
      setPending(false)
    }
  }

  function ask(text: string) {
    const trimmed = text.trim()
    if (!trimmed || !mode.live) return
    setQuestion('')
    void run({ question: trimmed }, () => api.ask(trimmed, health.data?.timeout_s))
  }

  function replay(id: string, text: string) {
    void run({ question: text, replay: id }, () => api.replay(id))
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    ask(question)
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      ask(question)
    }
  }

  if (health.loading) return <p role="status">Checking assistant mode…</p>
  if (health.error) return <p role="alert">{health.error}</p>

  return (
    <div className="flex min-h-[calc(100vh-8rem)] flex-col gap-6">
      <PageHeader
        eyebrow={`AI Assistant · ${mode.label}`}
        title="Ask GrantPilot"
        description="A LangGraph agent calls the MCP tools (catalog, eligibility, documents, PDF search) and answers with page citations. Evidence under each answer comes from the tool results, not from the model's text."
      />

      <ModeBanner mode={mode} mcp={health.data?.mcp} />

      <div className="flex-1 space-y-6">
        {turns.length === 0 && mode.live && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6">
            <p className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Sparkles className="h-4 w-4 text-brand-600" aria-hidden="true" /> Try a question</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" disabled={pending} onClick={() => ask(s)} className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-left text-sm text-slate-700 hover:border-brand-200 hover:bg-brand-50">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        <details open={!mode.live} className="rounded-2xl border border-slate-200 bg-white p-5">
          <summary className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <History className="h-4 w-4 text-brand-600" aria-hidden="true" /> Replay scenarios
            <span className="font-normal text-slate-500">· recorded model answers, tools run live</span>
          </summary>
          {scenarios.loading && <p className="mt-3 text-sm text-slate-500" role="status">Loading scenarios…</p>}
          {scenarios.error && <p className="mt-3 text-sm text-rose-700" role="alert">{scenarios.error}</p>}
          {scenarios.data && (
            <>
              <RecordingNote recording={scenarios.data.recording} />
              <ul className="mt-3 grid gap-2 md:grid-cols-2">
                {scenarios.data.scenarios.map((s) => (
                  <li key={s.id}>
                    <button type="button" disabled={pending} onClick={() => replay(s.id, s.question)}
                      className="flex h-full w-full items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-left text-sm text-slate-700 hover:border-brand-200 hover:bg-brand-50 disabled:opacity-60">
                      <PlayCircle className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
                      <span><span className="font-mono text-xs text-slate-500">{s.id}</span> {s.question}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </details>

        {turns.map((turn, index) => (
          <div key={index} className="space-y-3">
            <div className="flex justify-end gap-3">
              <p className="max-w-[85%] rounded-2xl rounded-tr-sm bg-navy-900 px-4 py-2.5 text-sm text-white">{turn.question}</p>
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-600"><User className="h-4 w-4" /></span>
            </div>
            <div className="flex gap-3">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-600 text-white"><Bot className="h-4 w-4" /></span>
              <div className="min-w-0 flex-1 space-y-2">
                {turn.replay && (
                  <p className="inline-flex flex-wrap items-center gap-1.5 rounded-lg border border-violet-200 bg-violet-50 px-2.5 py-1 text-xs font-medium text-violet-900">
                    <History className="h-3.5 w-3.5" aria-hidden="true" /> Replay {turn.replay}: recorded model answer
                    {turn.response?.recording && ` (${turn.response.recording.model}, ${turn.response.recording.recorded_utc.slice(0, 10)})`}
                    · MCP tools and checks run now · not a live generation
                  </p>
                )}
                {!turn.response && !turn.error && (
                  <p className="inline-flex items-center gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600" role="status">
                    <LoaderCircle className="h-4 w-4 animate-spin text-brand-600" />
                    {turn.replay ? 'Running the MCP tools for the recorded turns…' : 'Consulting the catalog and documents… this can take a minute.'}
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

      {mode.live ? (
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
      ) : (
        <EnableLive />
      )}
    </div>
  )
}

function ModeBanner({ mode, mcp }: { mode: Mode; mcp?: string }) {
  const Icon = mode.live ? Cpu : History
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm" role="status">
      <span className="mode-tag"><Icon className="h-4 w-4" aria-hidden="true" /> {mode.label}</span>
      <span className="text-slate-600">{mode.detail}</span>
      {mcp && (
        <span className={`ml-auto rounded-md px-2 py-0.5 text-xs font-medium ${mcp === 'ready' ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-900'}`}>
          MCP tools: {mcp}
        </span>
      )}
    </div>
  )
}

function RecordingNote({ recording }: { recording: Recording }) {
  return (
    <p className="mt-2 text-xs text-slate-500">
      Model turns recorded with {recording.model} ({recording.provider}) on {recording.recorded_utc.slice(0, 10)}. Each replay re-runs the
      same LangGraph agent and MCP tools on the current catalog and index, then re-checks every citation.
    </p>
  )
}

function EnableLive() {
  return (
    <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-5 text-sm text-slate-700">
      <p className="flex items-center gap-2 font-semibold text-slate-900"><Terminal className="h-4 w-4" aria-hidden="true" /> Enable live generation</p>
      <p className="mt-1">Restart the API in one of the live modes. Nothing switches provider on its own.</p>
      <pre className="mt-3 overflow-x-auto rounded-lg bg-navy-950 p-3 text-xs leading-relaxed text-slate-100">{`# Ollama Local (free, on this computer)
.\\deliverables\\Start-GrantPilot.ps1 -Mode Ollama
# Groq Live (free tier, needs GROQ_API_KEY in .env)
.\\deliverables\\Start-GrantPilot.ps1 -Mode Groq`}</pre>
    </div>
  )
}
