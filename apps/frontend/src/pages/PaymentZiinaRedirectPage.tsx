/**
 * Interstitial page: redirects to Ziina, and when user hits browser "Back"
 * from Ziina (history.back), redirects to cancel page instead of going to Ziina again.
 * This makes the top "Назад" button behave like Ziina's "Back" button.
 */
import { useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { tg } from '@/lib/telegram'

export function PaymentZiinaRedirectPage() {
  const [params] = useSearchParams()
  const ziinaUrl = params.get('url')
  const returnTo = params.get('return_to')
  const hasRedirected = useRef(false)

  useEffect(() => {
    if (!ziinaUrl) return

    const doRedirect = (toZiina: boolean) => {
      if (hasRedirected.current) return
      hasRedirected.current = true
      if (toZiina) {
        const url = decodeURIComponent(ziinaUrl)
        // In Telegram Mini App, openLink opens external URLs properly (Ziina payment);
        // window.location.href may be blocked for external domains.
        const webapp = tg()
        if (webapp?.openLink) {
          webapp.openLink(url)
        } else {
          window.location.href = url
        }
      } else if (returnTo) {
        window.location.replace(returnTo)
      }
    }

    const referrer = document.referrer || ''
    const cameBackFromZiina = referrer.includes('ziina')

    if (cameBackFromZiina && returnTo) {
      doRedirect(false)
    } else {
      doRedirect(true)
    }
  }, [ziinaUrl, returnTo])

  useEffect(() => {
    if (!returnTo) return

    const handlePageShow = (e: PageTransitionEvent) => {
      if (e.persisted) {
        window.location.replace(returnTo)
      }
    }
    window.addEventListener('pageshow', handlePageShow)
    return () => window.removeEventListener('pageshow', handlePageShow)
  }, [returnTo])

  return (
    <div className="flex min-h-screen items-center justify-center bg-tg-bg">
      <p className="text-tg-muted text-sm">Переход к оплате…</p>
    </div>
  )
}
