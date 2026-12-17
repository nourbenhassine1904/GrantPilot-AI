import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router'
import type { NavItem } from './navigation'
import { SpotlightCard } from './Motion'

export function FeatureCard({ item }: { item: NavItem }) {
  const Icon = item.icon
  return <SpotlightCard>
    <Link to={item.path} className="block h-full rounded-2xl p-5">
      <div className="flex items-center justify-between">
        <span className="icon-tile"><Icon size={20} /></span>
        <ArrowUpRight size={18} className="text-slate-500" />
      </div>
      <h3 className="mt-4 font-semibold">{item.label}</h3>
      <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{item.description}</p>
    </Link>
  </SpotlightCard>
}
