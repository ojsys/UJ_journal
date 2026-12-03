import { useQuery } from '@tanstack/react-query'
import { get } from './client'
import type { Me, RoleCode } from './types'

export function useMe() {
  return useQuery({ queryKey: ['me'], queryFn: () => get<Me>('/me/'), staleTime: 60_000 })
}

/** Send the browser to the Django login page, returning here afterwards. */
export function goToLogin() {
  const next = window.location.pathname + window.location.search
  window.location.href = `/login/?next=${encodeURIComponent(next)}`
}

/** Whether ``me`` holds any of ``roles`` on ``journalId`` (super admins always do). */
export function can(me: Me | undefined, journalId: number | undefined, roles: RoleCode[]): boolean {
  if (!me?.authenticated) return false
  if (me.is_super_admin) return true
  const j = me.journals?.find((x) => x.id === journalId)
  return !!j && j.roles.some((r) => roles.includes(r))
}

export const PRODUCTION: RoleCode[] = ['chief_editor', 'managing_editor']
export const CONTENT: RoleCode[] = ['chief_editor']
