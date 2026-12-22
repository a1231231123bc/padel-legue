import { useEffect, useId, useRef } from 'react'
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { CATEGORIES, aed, errorText } from './api'
import type { Category } from './api'

export function Button({
  variant = 'secondary',
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'quiet' }) {
  return <button type="button" {...props} className={clsx('acc-btn', `acc-btn-${variant}`, className)} />
}

export function Card({ title, aside, children, className }: {
  title?: string
  aside?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={clsx('acc-card', className)}>
      {title && (
        <div className="acc-card-head">
          <h2>{title}</h2>
          {aside}
        </div>
      )}
      {children}
    </section>
  )
}

export function Kpi({ label, value, note, hero }: {
  label: string
  value: ReactNode
  note?: ReactNode
  hero?: boolean
}) {
  return (
    <section className={clsx('acc-card acc-kpi', hero && 'acc-kpi-hero')}>
      <span className="acc-muted">{label}</span>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </section>
  )
}

export function Chips<T extends string>({ label, value, options, onChange }: {
  label: string
  value: T
  options: [T, string][]
  onChange: (value: T) => void
}) {
  return (
    <div className="acc-chips" role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>
          {text}
        </button>
      ))}
    </div>
  )
}

export function Field({ label, hint, ...props }: InputHTMLAttributes<HTMLInputElement> & {
  label: string
  hint?: string
}) {
  const id = useId()
  return (
    <div className="acc-field">
      <label htmlFor={id}>{label}</label>
      <input id={id} {...props} />
      {hint && <small>{hint}</small>}
    </div>
  )
}

export function Check({ label, checked, onChange }: {
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
}) {
  return (
    <label className="acc-check">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  )
}

export function Dialog({ title, onClose, children }: {
  title: string
  onClose: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      className="acc-dialog"
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onMouseDown={(e) => e.target === ref.current && onClose()}
    >
      <div className="acc-dialog-body">
        <div className="acc-card-head">
          <h2>{title}</h2>
          <Button variant="quiet" onClick={onClose}>Закрыть</Button>
        </div>
        {children}
      </div>
    </dialog>
  )
}

export function Confirm({ title, text, action, busy, error, onConfirm, onClose }: {
  title: string
  text: ReactNode
  action: string
  busy: boolean
  error: unknown
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <Dialog title={title} onClose={onClose}>
      <p className="acc-text">{text}</p>
      <ErrorNote error={error} />
      <div className="acc-actions">
        <Button variant="primary" disabled={busy} onClick={onConfirm}>{action}</Button>
        <Button onClick={onClose}>Отмена</Button>
      </div>
    </Dialog>
  )
}

export function ErrorNote({ error }: { error: unknown }) {
  return error ? <p role="alert" className="acc-error">{errorText(error)}</p> : null
}

export function CategoryBars({ data }: { data: Partial<Record<Category, number>> }) {
  const rows = (Object.entries(data) as [Category, number][])
    .filter(([, amount]) => amount > 0)
    .sort((a, b) => b[1] - a[1])
  if (!rows.length) return <p className="acc-muted">Расходов пока нет.</p>
  const total = rows.reduce((sum, [, amount]) => sum + amount, 0)
  return (
    <ul className="acc-bars">
      {rows.map(([name, amount]) => (
        <li key={name}>
          <span>{CATEGORIES[name]}</span>
          <b>{aed(amount)}</b>
          <i title={`${Math.round((amount / total) * 100)}% расходов`}>
            <span style={{ width: `${(amount / rows[0][1]) * 100}%` }} />
          </i>
        </li>
      ))}
    </ul>
  )
}

export function Progress({ value, max, mark }: { value: number; max: number; mark?: number }) {
  const pct = (n: number) => `${max > 0 ? Math.min(100, Math.max(0, (n / max) * 100)) : 0}%`
  return (
    <div className="acc-progress" aria-hidden="true">
      <span style={{ width: pct(value) }} />
      {mark !== undefined && mark <= max && <i style={{ left: pct(mark) }} />}
    </div>
  )
}

export function Loading({ error, retry }: { error?: unknown; retry?: () => void }) {
  if (!error) return <div className="acc-loading" role="status" aria-label="Загрузка" />
  return (
    <Card>
      <p className="acc-text">Не получилось загрузить данные.</p>
      <Button onClick={retry}>Попробовать ещё раз</Button>
    </Card>
  )
}

/** Any change may move totals on every screen, so everything is refetched. */
export function useSave<V, R>(fn: (vars: V) => Promise<R>, onDone?: (result: R) => void) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: ['acc'] })
      onDone?.(result)
    },
  })
}
