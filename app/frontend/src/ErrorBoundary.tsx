import { Component, type ReactNode } from 'react'

/** A render crash degrades to a readable card instead of a blank page. */
export class ErrorBoundary extends Component<{ children: ReactNode; label?: string }, { error: Error | null }> {
  state = { error: null as Error | null }
  static getDerivedStateFromError(error: Error) { return { error } }
  componentDidCatch(error: Error) { console.error('GeoCanvas render error', error) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="error-card" role="alert">
        <b>{this.props.label ?? 'Something broke while drawing this panel.'}</b>
        <pre style={{ whiteSpace: 'pre-wrap', fontSize: 12 }}>{this.state.error.message}</pre>
        <button className="btn" onClick={() => this.setState({ error: null })}>Try again</button>
      </div>
    )
  }
}
