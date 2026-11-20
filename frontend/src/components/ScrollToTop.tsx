import { useEffect } from 'react'
import { useLocation } from 'react-router'

/** Reset the scroll position when the route changes (BrowserRouter keeps it otherwise). */
export function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [pathname])
  return null
}
