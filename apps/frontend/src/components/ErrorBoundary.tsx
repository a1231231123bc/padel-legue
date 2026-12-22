import { Component, type ErrorInfo, type ReactNode } from 'react'
import { tr } from '@/i18n'

interface Props {
  children: ReactNode
  fallback?: ReactNode
}

interface State {
  hasError: boolean
  error: Error | null
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // eslint-disable-next-line no-console
    console.error('[ErrorBoundary] Uncaught error:', error, info.componentStack)
  }

  handleReload = (): void => {
    window.location.reload()
  }

  handleHome = (): void => {
    window.location.href = '/home'
  }

  render(): ReactNode {
    if (!this.state.hasError) return this.props.children
    if (this.props.fallback) return this.props.fallback

    return (
      <div className="min-h-screen bg-tg-bg max-w-md mx-auto flex items-center justify-center px-6">
        <div className="flex flex-col items-center gap-4 text-center">
          <div className="text-5xl">⚠️</div>
          <h1 className="text-tg-text text-lg font-semibold">{tr('Что-то пошло не так')}</h1>
          <p className="text-tg-muted text-sm">
            {tr('Попробуйте перезагрузить приложение. Если проблема повторяется — напишите нам.')}
          </p>
          {this.state.error?.message && (
            <pre className="mt-2 max-h-32 overflow-auto rounded bg-tg-bg-secondary p-2 text-xs text-tg-muted">
              {this.state.error.message}
            </pre>
          )}
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              onClick={this.handleReload}
              className="rounded-lg bg-tg-accent px-4 py-2 text-sm font-medium text-white"
            >
              {tr('Перезагрузить')}
            </button>
            <button
              type="button"
              onClick={this.handleHome}
              className="rounded-lg border border-tg-border px-4 py-2 text-sm font-medium text-tg-text"
            >
              {tr('На главную')}
            </button>
          </div>
        </div>
      </div>
    )
  }
}
