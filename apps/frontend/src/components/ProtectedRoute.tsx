import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { usersApi } from '@/lib/api'

type Role = 'user' | 'organizer' | 'admin' | 'superadmin'

interface Props {
  /** Allowed roles. Defaults to admin/superadmin. */
  roles?: Role[]
  /** Path to redirect to when access is denied. Defaults to /admin (login). */
  redirectTo?: string
  children: ReactNode
}

/**
 * Gates child routes based on the current user's role from /api/v1/users/me.
 * Server still enforces authorization — this is for UX so admin pages
 * don't flash before role check.
 */
export function ProtectedRoute({
  roles = ['admin', 'superadmin'],
  redirectTo = '/admin',
  children,
}: Props) {
  const { data: me, isLoading, isError } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
  })

  if (isLoading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-tg-accent/20 border-t-tg-accent" />
      </div>
    )
  }

  if (isError || !me || !roles.includes(me.role as Role)) {
    return <Navigate to={redirectTo} replace />
  }

  return <>{children}</>
}
