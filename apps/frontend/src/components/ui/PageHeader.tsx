import { useNavigate } from 'react-router-dom'
import { cn } from '@/lib/utils'

interface PageHeaderProps {
  title: string
  backTo?: string
  className?: string
}

export function PageHeader({ title, backTo, className }: PageHeaderProps) {
  const navigate = useNavigate()

  return (
    <div className={cn('flex items-center gap-3 px-4 pt-2 pb-4', className)}>
      {backTo !== undefined && (
        <button
          onClick={() => (backTo ? navigate(backTo) : navigate(-1))}
          className="w-8 h-8 rounded-full bg-white/7 flex items-center justify-center text-sm flex-shrink-0"
        >
          ←
        </button>
      )}
      <span className="text-base font-extrabold">{title}</span>
    </div>
  )
}
