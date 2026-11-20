import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router'

import type { NavItem } from './navigation'

/** Shortcut card to one of the main GrantPilot features. */
export function FeatureCard({ item }: { item: NavItem }) {
  const Icon = item.icon
  return (
    <Link
      to={item.path}
      className="group flex flex-col rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-md focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:outline-none"
    >
      <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600 ring-1 ring-brand-100">
        <Icon className="h-5 w-5" />
      </span>
      <h3 className="mt-5 text-base font-semibold text-slate-900">{item.label}</h3>
      <p className="mt-1.5 flex-1 text-sm leading-relaxed text-slate-600">{item.description}</p>
      <span className="mt-5 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700">
        Open
        <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
      </span>
    </Link>
  )
}
