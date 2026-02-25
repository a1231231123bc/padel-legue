import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { cn } from '@/lib/utils'
import { tg } from '@/lib/telegram'

interface PageHeaderProps {
  title: string
  backTo?: string
  className?: string
}

export function PageHeader({ title, backTo, className }: PageHeaderProps) {
  const navigate = useNavigate()

  useEffect(() => {
    if (backTo === undefined) return

    let backButton: NonNullable<ReturnType<typeof tg>>['BackButton'] | undefined
    const onBack = () => {
      if (backTo) navigate(backTo)
      else navigate(-1)
    }

    try {
      const webapp = tg()
      backButton = webapp?.BackButton
      if (!webapp || !backButton) return

      const canUseBackButton =
        typeof backButton.onClick === 'function'
        && typeof backButton.offClick === 'function'
        && typeof backButton.show === 'function'
        && typeof backButton.hide === 'function'

      if (!canUseBackButton) return

      backButton.onClick(onBack)
      backButton.show()
    } catch {
      // ignore Telegram client-specific BackButton errors
      return
    }

    return () => {
      if (!backButton) return
      try {
        backButton.offClick(onBack)
        backButton.hide()
      } catch {
        // ignore Telegram client-specific BackButton errors
      }
    }
  }, [backTo, navigate])

  return (
    <div className={cn('flex items-center px-4 pt-2 pb-4', className)}>
      {title ? <span className="text-base font-extrabold">{title}</span> : null}
    </div>
  )
}
