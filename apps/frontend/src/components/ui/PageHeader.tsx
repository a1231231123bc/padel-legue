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
    if (!webapp || backTo === undefined) return

    const onBack = () => {
      if (backTo) navigate(backTo)
      else navigate(-1)
    }

    webapp.BackButton.onClick(onBack)
    webapp.BackButton.show()

    return () => {
      webapp.BackButton.offClick(onBack)
      webapp.BackButton.hide()
    }
  }, [backTo, navigate])

  return (
    <div className={cn('flex items-center px-4 pt-2 pb-4', className)}>
      {title ? <span className="text-base font-extrabold">{title}</span> : null}
    </div>
  )
}
