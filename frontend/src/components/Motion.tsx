// Lightweight adaptations of React Bits FadeContent and SpotlightCard, David Haz.
// See public/react-bits-license.txt. No scroll library, animation loop or hidden initial state.
import type { ReactNode } from 'react'

export function FadeContent({ children }: { children: ReactNode }) {
  return <div className="fade-content">{children}</div>
}

export function SpotlightCard({ children }: { children: ReactNode }) {
  return (
    <div className="spotlight" onPointerMove={(event) => {
      if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
      const card = event.currentTarget
      const bounds = card.getBoundingClientRect()
      card.style.setProperty('--pointer-x', (event.clientX - bounds.left) + 'px')
      card.style.setProperty('--pointer-y', (event.clientY - bounds.top) + 'px')
    }}>
      {children}
    </div>
  )
}
