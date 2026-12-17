import { ArrowRight, BookOpenCheck, Quote, Workflow } from 'lucide-react'
import { Link } from 'react-router'
import { BudgetBars } from '../components/BudgetBars'
import { CatalogStats } from '../components/CatalogStats'
import { FeatureCard } from '../components/FeatureCard'
import { InfoCard } from '../components/InfoCard'
import { NAV_ITEMS } from '../components/navigation'

// What the backend actually does, in order (src/grantpilot: ingest, search, mcp_server, agent).
const PIPELINE: [string, string][] = [
  ['Ingestion', 'PyMuPDF pages → 1,450 chunks'],
  ['Hybrid RAG', 'MiniLM vectors + BM25 in Qdrant'],
  ['MCP', '6 tools over SQLite and the index'],
  ['LangGraph', 'agent picks and calls the tools'],
  ['Checks', 'page, quote and figure verification'],
]

export function DashboardPage() {
  return (
    <div className="space-y-8">
      <section className="flight">
        <div className="relative z-10 max-w-xl">
          <p className="kicker">Horizon Europe · 2026–27</p>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">Funding workspace</h1>
          <p className="mt-3 max-w-md text-sm leading-relaxed text-indigo-100 sm:text-base">
            An evidence-grounded assistant for Horizon Europe funding: explore structured Cluster 5 topics, compare
            their conditions and ask questions answered from the official 2026–2027 work programme, page by page.
          </p>
          <p className="mt-2 text-xs text-indigo-200">Catalog scope: 4 structured topics from 3 official PDFs, not the whole programme.</p>
          <Link className="mt-6 inline-flex items-center gap-3 rounded-lg bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 hover:bg-indigo-50" to="/explorer">
            Explore funding <ArrowRight size={16} />
          </Link>
        </div>
        <svg aria-hidden="true" className="flight-map" viewBox="0 0 400 260" fill="none">
          <g stroke="#b3c4ff" strokeWidth=".8" opacity=".32">
            {[55,87,119,151,183,215].map(r => <circle key={r} cx="268" cy="92" r={r} />)}
            <path d="M28 92H400 M268 0V260 M108 -68L428 252 M108 252L428 -68" />
          </g>
          <path d="M-12 227C75 130 150 260 184 181S91 133 145 178Q189 210 260 102" stroke="#bdd2ff" strokeWidth="2" strokeDasharray="4 7" />
          <g stroke="white" strokeWidth="1.5" strokeLinejoin="round">
            <path d="M210 83L336 39L276 154L262 106Z" fill="#a5baf8"/>
            <path d="M210 83L336 39L262 106Z" fill="#eef4ff"/>
            <path d="M262 106L336 39L247 96L239 130Z" fill="#768be7"/>
          </g>
          <circle cx="79" cy="187" r="5" fill="#7de5d8" />
        </svg>
      </section>
      <section>
        <h2 className="section-heading">Catalog overview</h2>
        <CatalogStats />
        <div className="mt-4"><BudgetBars /></div>
      </section>
      <section>
        <h2 className="section-heading">Where would you like to start?</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {NAV_ITEMS.slice(1).map(item => <FeatureCard item={item} key={item.path} />)}
        </div>
      </section>
      <section>
        <h2 className="section-heading">How GrantPilot works</h2>
        <ol className="pipeline mb-4" aria-label="Processing pipeline">
          {PIPELINE.map(([title, detail]) => (
            <li key={title}><span className="font-semibold text-slate-900">{title}</span><span className="text-xs text-slate-500">{detail}</span></li>
          ))}
        </ol>
        <div className="grid gap-4 md:grid-cols-3">
          <InfoCard icon={Quote} title="Original evidence">Each documented field includes the physical PDF page and the original wording.</InfoCard>
          <InfoCard icon={Workflow} title="Local tools">The agent uses six MCP tools to look up topics, documents and conditions.</InfoCard>
          <InfoCard icon={BookOpenCheck} title="Your assessment">Review missing facts and exceptions with the funding authority before applying.</InfoCard>
        </div>
      </section>
    </div>
  )
}
