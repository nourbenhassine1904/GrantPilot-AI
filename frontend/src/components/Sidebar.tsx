import { Library, X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { NavLink } from 'react-router'
import { Logo } from './Logo'
import { NAV_ITEMS } from './navigation'

interface SidebarProps { open: boolean; onClose: () => void }

export function Sidebar({ open, onClose }: SidebarProps) {
  const drawer = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = drawer.current
    if (open) el?.showModal()
    else el?.close()
  }, [open])
  const links = (
    <div className="rail">
      <div className="flex items-center justify-between px-5 py-6">
        <Logo />
        <button onClick={onClose} className="p-2 lg:hidden" aria-label="Close navigation"><X size={18} /></button>
      </div>
      <nav aria-label="Workspace" className="px-3">
        <p className="kicker px-3 pt-6 pb-3">Workspace</p>
        {NAV_ITEMS.map(({ path, label, icon: Icon }) => (
          <NavLink key={path} to={path} end={path === '/'} onClick={onClose}
            className={({ isActive }) => 'rail-link' + (isActive ? ' current' : '')}>
            <Icon size={18} aria-hidden="true" />{label}
          </NavLink>
        ))}
      </nav>
      <div className="mt-auto p-4">
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <Library className="mb-3 text-brand-700" size={20} />
          <p className="text-sm font-semibold">Horizon Europe</p>
          <p className="mt-1 text-xs leading-5 text-slate-600">Work programme 2026–27<br />Cluster 5 and general rules</p>
        </div>
      </div>
    </div>
  )
  return <>
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">{links}</aside>
    <dialog ref={drawer} onCancel={onClose} onClick={e => { if (e.target === drawer.current) onClose() }}
      aria-label="Navigation" className="m-0 h-dvh max-h-none w-72 backdrop:bg-navy-950/50">{open && links}</dialog>
  </>
}
