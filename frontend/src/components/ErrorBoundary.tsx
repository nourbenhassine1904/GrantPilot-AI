import { Component, type ErrorInfo, type ReactNode } from 'react'

import { ErrorState } from './States'

interface State {
  error?: Error
}

/** Keeps the shell (sidebar, top bar) usable when one page crashes. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = {}

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[GrantPilot] page crashed', error, info.componentStack)
  }

  render() {
    if (this.state.error) {
      return <ErrorState message={`This page failed to display (${this.state.error.message}). Choose another page or reload.`} />
    }
    return this.props.children
  }
}
