import { Compass } from 'lucide-react'
import { Link } from 'react-router'

export function NotFoundPage() {
  return (
    <div className="flex flex-col items-center py-20 text-center">
      <Compass className="h-10 w-10 text-slate-400" />
      <h1 className="mt-4 text-xl font-semibold text-slate-900">Page not found</h1>
      <p className="mt-1 text-sm text-slate-600">This page does not exist.</p>
      <Link to="/" className="mt-6 text-sm font-medium text-brand-700 hover:underline">
        Back to dashboard
      </Link>
    </div>
  )
}
