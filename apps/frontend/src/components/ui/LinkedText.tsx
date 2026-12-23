import type { MouseEvent } from 'react'
import { tg } from '@/lib/telegram'

const URL_RE = /(https?:\/\/[^\s<>"]+)/

/** Telegram ignores plain links in some clients, so hand them to its own API. */
function openLink(e: MouseEvent, url: string) {
  const webapp = tg()
  if (!webapp?.openLink) return // the browser follows the href
  try {
    if (/^https?:\/\/t\.me\//.test(url) && webapp.openTelegramLink) webapp.openTelegramLink(url)
    else webapp.openLink(url)
    e.preventDefault()
  } catch {
    // the browser follows the href
  }
}

/** Plain text in which web addresses can be tapped. */
export function LinkedText({ text }: { text: string }) {
  return (
    <>
      {text.split(URL_RE).map((part, i) => {
        if (i % 2 === 0) return part
        // Punctuation after an address belongs to the sentence, not to the link.
        const url = part.replace(/[.,;:!?)\]»]+$/, '')
        return (
          <span key={i}>
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              onClick={(e) => openLink(e, url)}
              className="text-tg-accent underline underline-offset-2 break-all active:opacity-70"
            >
              {url}
            </a>
            {part.slice(url.length)}
          </span>
        )
      })}
    </>
  )
}
