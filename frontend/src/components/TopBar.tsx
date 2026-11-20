import { ChevronRight, Menu } from 'lucide-react'
import { useLocation } from 'react-router'

import { useApiHealth } from '../hooks/useApiHealth'
import { NAV_ITEMS } from './navigation'
import { StatusBadge } from './StatusBadge'

export function TopBar({ onMenu }: { onMenu: () => void }) {
  const { pathname } = useLocation()
  const status = useApiHealth()
  const current =
    NAV_ITEMS.find((item) => item.path === pathname || (item.path !== '/' && pathname.startsWith(`${item.path}/`)))
      ?.label ?? 'Not found'

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/85 px-4 backdrop-blur sm:px-6">
      <button
        type="button"
        onClick={onMenu}
        className="rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
        aria-label="Open navigation"
      >
        <Menu className="h-5 w-5" />
      </button>
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-sm">
        <span className="hidden text-slate-500 sm:inline">Workspace</span>
        <ChevronRight className="hidden h-4 w-4 text-slate-400 sm:inline" aria-hidden="true" />
        <span className="truncate font-semibold text-slate-900">{current}</span>
      </nav>
      <div className="ml-auto flex items-center gap-3">
        <StatusBadge status={status} />
      </div>
    </header>
  )
}
