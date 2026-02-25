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
    const webapp = tg()
    const backButton = webapp?.BackButton
    if (!webapp || !backButton || backTo === undefined) return

    const onBack = () => {
      if (backTo) navigate(backTo)
      else navigate(-1)
    }

    const canUseBackButton =
      typeof backButton.onClick === 'function'
      && typeof backButton.offClick === 'function'
      && typeof backButton.show === 'function'
      && typeof backButton.hide === 'function'

    if (!canUseBackButton) return

    try {
      backButton.onClick(onBack)
      backButton.show()
    } catch {
      return
    }

    return () => {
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
