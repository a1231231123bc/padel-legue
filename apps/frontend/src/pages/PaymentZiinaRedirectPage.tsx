/**
 * Interstitial page: redirects to Ziina, and when user hits browser "Back"
 * from Ziina (history.back), redirects to cancel page instead of going to Ziina again.
 * This makes the top "Назад" button behave like Ziina's "Back" button.
 */
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { tr } from '@/i18n'

const ZIINA_HOST_ALLOWLIST = ['ziina.com', 'pay.ziina.com']

function isSafeZiinaUrl(rawUrl: string): boolean {
  try {
    const url = new URL(rawUrl)
    if (url.protocol !== 'https:') return false
    return ZIINA_HOST_ALLOWLIST.some(
      (host) => url.hostname === host || url.hostname.endsWith(`.${host}`),
    )
  } catch {
    return false
  }
}

function isSafeReturnTo(rawUrl: string): boolean {
  // Only allow same-origin relative paths to prevent open redirect
  return rawUrl.startsWith('/') && !rawUrl.startsWith('//')
}

export function PaymentZiinaRedirectPage() {
  const [params] = useSearchParams()
  const ziinaUrl = params.get('url')
  const returnTo = params.get('return_to')
  const hasRedirected = useRef(false)
  const [error, setError] = useState<string | null>(null)

  const decodedZiinaUrl = ziinaUrl ? decodeURIComponent(ziinaUrl) : null
  const safeZiinaUrl = decodedZiinaUrl && isSafeZiinaUrl(decodedZiinaUrl) ? decodedZiinaUrl : null
  const safeReturnTo = returnTo && isSafeReturnTo(returnTo) ? returnTo : null

  useEffect(() => {
    if (!ziinaUrl) return
    if (!safeZiinaUrl) {
      setError(tr('Некорректный адрес платежа'))
      return
    }

    const doRedirect = (toZiina: boolean) => {
      if (hasRedirected.current) return
      hasRedirected.current = true
      if (toZiina) {
        // Defer navigation so WebView is ready (fixes "Записаться" from bot message)
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            window.location.href = safeZiinaUrl
          })
        })
      } else if (safeReturnTo) {
        window.location.replace(safeReturnTo)
      }
    }

    const referrer = document.referrer || ''
    const cameBackFromZiina = referrer.includes('ziina')

    if (cameBackFromZiina && safeReturnTo) {
      doRedirect(false)
    } else {
      doRedirect(true)
    }
  }, [ziinaUrl, safeZiinaUrl, safeReturnTo])

  useEffect(() => {
    if (!safeReturnTo) return

    const handlePageShow = (e: PageTransitionEvent) => {
      if (e.persisted) {
        window.location.replace(safeReturnTo)
      }
    }
    window.addEventListener('pageshow', handlePageShow)
    return () => window.removeEventListener('pageshow', handlePageShow)
  }, [safeReturnTo])

  return (
    <div className="flex min-h-screen items-center justify-center bg-tg-bg">
      <p className="text-tg-muted text-sm">{error ?? tr('Переход к оплате…')}</p>
    </div>
  )
}
