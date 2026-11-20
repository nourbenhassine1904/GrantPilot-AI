import logoMark from '../assets/logo-mark.svg'

export function Logo({ inverted = false }: { inverted?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <img src={logoMark} alt="" className="h-8 w-8" />
      <span className={`text-lg font-semibold tracking-tight ${inverted ? 'text-white' : 'text-slate-900'}`}>
        GrantPilot
        <span className="ml-1.5 rounded-md bg-brand-500/15 px-1.5 py-0.5 text-xs font-semibold text-brand-500">
          AI
        </span>
      </span>
    </div>
  )
}
