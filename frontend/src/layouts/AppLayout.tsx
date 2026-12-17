import { useState } from 'react'
import { Outlet, useLocation } from 'react-router'

import { ErrorBoundary } from '../components/ErrorBoundary'
import { FadeContent } from '../components/Motion'
import { ScrollToTop } from '../components/ScrollToTop'
import { Sidebar } from '../components/Sidebar'
import { TopBar } from '../components/TopBar'

export function AppLayout() {
  const [menuOpen, setMenuOpen] = useState(false)
  const { pathname } = useLocation()
  return (
    <div className="min-h-full">
      <ScrollToTop />
      <a href="#content" className="sr-only z-50 rounded-md bg-white px-3 py-2 text-sm focus:not-sr-only focus:fixed focus:top-3 focus:left-3">
        Skip to content
      </a>
      <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)} />
      <div className="flex min-h-full flex-col lg:pl-64">
        <TopBar onMenu={() => setMenuOpen(true)} />
        <main id="content" className="flex-1 px-4 py-8 sm:px-6 lg:px-10">
          <div className="mx-auto min-w-0 max-w-6xl">
            {/* key: a crash on one page is cleared by navigating elsewhere */}
            <ErrorBoundary key={pathname}>
              <FadeContent><Outlet /></FadeContent>
            </ErrorBoundary>
          </div>
        </main>
      </div>
    </div>
  )
}
