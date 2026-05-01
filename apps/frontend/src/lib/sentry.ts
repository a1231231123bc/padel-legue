/**
 * Sentry init — opt-in via VITE_SENTRY_DSN.
 *
 * Importing this module without a DSN is a no-op (no network calls, no
 * global state). Call `initSentry()` once at app bootstrap (main.tsx).
 */
import * as Sentry from '@sentry/react'

const ENABLED = Boolean(import.meta.env.VITE_SENTRY_DSN)

export function initSentry(): void {
  if (!ENABLED) return

  Sentry.init({
    dsn: import.meta.env.VITE_SENTRY_DSN as string,
    environment: import.meta.env.MODE,
    integrations: [
      Sentry.browserTracingIntegration(),
    ],
    tracesSampleRate: Number(import.meta.env.VITE_SENTRY_TRACES_RATE ?? 0),
    // Telegram Mini App can be loaded inside a webview where some browser
    // APIs (like history) behave oddly — keep PII off and let the user
    // share request_id manually if needed.
    sendDefaultPii: false,
  })
}

/** Re-export Sentry's React error boundary for use in App.tsx if desired. */
export const SentryErrorBoundary = Sentry.ErrorBoundary
