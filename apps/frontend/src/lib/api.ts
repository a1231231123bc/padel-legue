/**
 * Barrel re-export for backward compatibility.
 *
 * New code SHOULD import from the specific domain module
 * (e.g. `@/lib/api/tournaments`) instead of this file. The split happened
 * 2026-05; existing imports keep working through these re-exports.
 */

export { api, paymentsApi, getInitData } from '@/lib/apiClient'

// Domain modules
export * from '@/lib/api/courts'
export * from '@/lib/api/users'
export * from '@/lib/api/bookings'
export * from '@/lib/api/tournaments'
export * from '@/lib/api/notifications'
export * from '@/lib/api/admin'
export * from '@/lib/api/payments'
export * from '@/lib/api/rules'
