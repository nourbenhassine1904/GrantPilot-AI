import { BookOpenCheck, Info, Quote, ShieldCheck, Workflow } from 'lucide-react'

import { CatalogStats } from '../components/CatalogStats'
import { FeatureCard } from '../components/FeatureCard'
import { InfoCard } from '../components/InfoCard'
import { NAV_ITEMS } from '../components/navigation'
import { PageHeader } from '../components/PageHeader'

export function DashboardPage() {
  const features = NAV_ITEMS.filter((item) => item.path !== '/')
  return (
    <div className="space-y-10">
      <section className="relative overflow-hidden rounded-3xl bg-navy-900 px-6 py-10 text-white sm:px-10">
        <div className="absolute -top-24 -right-24 h-72 w-72 rounded-full bg-brand-500/20 blur-3xl" aria-hidden="true" />
        <div className="relative max-w-2xl">
          <p className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-brand-100">
            <ShieldCheck className="h-3.5 w-3.5" /> Evidence-grounded funding intelligence
          </p>
          <h1 className="mt-4 text-3xl font-semibold tracking-tight sm:text-4xl">
            Navigate Horizon Europe funding with sources you can check.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-slate-300 sm:text-base">
            GrantPilot AI helps you explore funding topics, compare opportunities and ask questions. Every fact
            comes with the document and the PDF page that support it.
          </p>
        </div>
      </section>

      <div className="space-y-2">
        <p className="text-xs font-medium text-slate-500">Live from the catalog</p>
        <CatalogStats />
      </div>

      <section aria-labelledby="features" className="space-y-4">
        <PageHeader
          eyebrow="Get started"
          title="What would you like to do?"
          description="Choose a workspace. Each module reads the GrantPilot API and shows the PDF page behind every value."
        />
        <h2 id="features" className="sr-only">Features</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((item) => (
            <FeatureCard key={item.path} item={item} />
          ))}
        </div>
      </section>

      <section aria-labelledby="how" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="how" className="text-lg font-semibold text-slate-900">How GrantPilot works</h2>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">
            <Info className="h-3.5 w-3.5" /> Product overview
          </span>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <InfoCard icon={Quote} title="Verbatim evidence">
            Dates, budgets and requirements are extracted from the official work programme with the exact quote
            and physical page that prove them.
          </InfoCard>
          <InfoCard icon={Workflow} title="Tool-based agent">
            The assistant queries the catalog through MCP tools, then answers only from the results it received.
          </InfoCard>
          <InfoCard icon={BookOpenCheck} title="Checkable answers">
            Missing information is stated as missing. GrantPilot reports documented conditions and never decides
            eligibility for you.
          </InfoCard>
        </div>
      </section>
    </div>
  )
}
