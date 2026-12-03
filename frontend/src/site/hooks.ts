import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ApiError, get } from '../api/client'
import type { SiteInfo } from './types'

export const pub = <T,>(path: string) => get<T>(`/public/${path}`)

export function useSite() {
  return useQuery({ queryKey: ['public', 'site'], queryFn: () => pub<SiteInfo>('site/'), staleTime: 5 * 60_000 })
}

/** Keep the tab title right as React moves between pages (Django set it for the first load). */
export function useTitle(title: string | undefined) {
  const { data } = useSite()
  useEffect(() => {
    if (!data) return
    document.title = title ? `${title} · ${data.site_title}` : data.site_title
  }, [title, data])
}

export const isNotFound = (e: unknown) => e instanceof ApiError && e.status === 404

export function formatLongDate(iso: string | null | undefined) {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })
}
