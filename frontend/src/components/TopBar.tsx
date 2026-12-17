import { ChevronRight, Cpu, History, Menu } from 'lucide-react'
import { useLocation } from 'react-router'
import { modeLabel, useApiHealth } from '../hooks/useApiHealth'
import { NAV_ITEMS } from './navigation'
import { StatusBadge } from './StatusBadge'

export function TopBar({ onMenu }: { onMenu: () => void }) {
  const { pathname } = useLocation()
  const { health, status } = useApiHealth()
  const current = NAV_ITEMS.find(item => item.path === pathname ||
    (item.path !== '/' && pathname.startsWith(item.path + '/')))?.label ?? 'Not found'
  const Icon = health?.generation === 'offline' ? History : Cpu
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-2 border-b border-slate-200 bg-white px-3 sm:px-6 lg:px-10">
      <button type="button" onClick={onMenu} className="rounded-lg p-2 text-slate-700 lg:hidden" aria-label="Open navigation">
        <Menu size={19} />
      </button>
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
        <span className="hidden text-slate-500 md:inline">Workspace</span>
        <ChevronRight className="hidden text-slate-400 md:inline" size={14} />
        <span className="truncate font-semibold">{current}</span>
      </nav>
      <div className="ml-auto flex shrink-0 items-center gap-3">
        <span className="mode-tag" role="status">
          <Icon size={15} />{status === 'checking' ? 'Connecting…' : modeLabel(health)}
        </span>
        {health?.mcp && <span className="hidden text-xs text-slate-600 xl:inline">MCP · {health.mcp}</span>}
        <div className={status === 'online' ? 'hidden sm:block' : ''}><StatusBadge status={status} /></div>
      </div>
    </header>
  )
}
