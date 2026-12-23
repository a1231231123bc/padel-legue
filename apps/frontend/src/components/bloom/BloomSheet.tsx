import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

import { tr } from '@/i18n'

/** A dialog over the page; a tap outside closes it. */
export function BloomSheet({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  return createPortal(
    <div className="fixed inset-0 z-[220] flex items-end sm:items-center justify-center p-4">
      <button aria-label={tr('Закрыть')} className="absolute inset-0 bg-black/60" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        className="relative w-full max-w-md max-h-[85vh] overflow-y-auto bg-tg-card border border-tg-border rounded-tg p-4"
      >
        {children}
      </div>
    </div>,
    document.body,
  )
}
