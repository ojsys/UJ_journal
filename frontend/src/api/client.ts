/** Thin fetch wrapper for the Django JSON API (same origin, session cookie). */

export class ApiError extends Error {
  status: number
  data: unknown
  constructor(status: number, data: unknown) {
    super(errorMessage(data) || `Request failed (${status})`)
    this.status = status
    this.data = data
  }
  /** Field errors from a DRF 400, keyed by field name. */
  get fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {}
    if (this.data && typeof this.data === 'object' && !Array.isArray(this.data)) {
      for (const [k, v] of Object.entries(this.data as Record<string, unknown>)) {
        out[k] = Array.isArray(v) ? String(v[0]) : typeof v === 'string' ? v : JSON.stringify(v)
      }
    }
    return out
  }
}

function errorMessage(data: unknown): string {
  if (!data) return ''
  if (typeof data === 'string') return data
  if (Array.isArray(data)) return data.map(String).join(' ')
  if (typeof data === 'object') {
    const d = data as Record<string, unknown>
    if (typeof d.detail === 'string') return d.detail
    if (Array.isArray(d.non_field_errors)) return String(d.non_field_errors[0])
    const first = Object.entries(d)[0]
    if (first) {
      const [k, v] = first
      return `${k.replace(/_/g, ' ')}: ${Array.isArray(v) ? v[0] : String(v)}`
    }
  }
  return ''
}

export function csrfToken(): string {
  const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)
  return m ? decodeURIComponent(m[1]) : ''
}

type Options = { method?: string; body?: unknown }

export async function api<T = unknown>(path: string, opts: Options = {}): Promise<T> {
  const method = opts.method ?? (opts.body ? 'POST' : 'GET')
  const headers: Record<string, string> = { Accept: 'application/json' }
  let body: BodyInit | undefined
  if (opts.body instanceof FormData) {
    body = opts.body
  } else if (opts.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(opts.body)
  }
  if (method !== 'GET') headers['X-CSRFToken'] = csrfToken()

  const res = await fetch(`/api/v1${path}`, { method, headers, body, credentials: 'same-origin' })
  const text = await res.text()
  let data: unknown = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (!res.ok) throw new ApiError(res.status, data)
  return data as T
}

export const get = <T,>(path: string) => api<T>(path)
export const post = <T,>(path: string, body?: unknown) => api<T>(path, { method: 'POST', body: body ?? {} })
export const patch = <T,>(path: string, body: unknown) => api<T>(path, { method: 'PATCH', body })
export const put = <T,>(path: string, body: unknown) => api<T>(path, { method: 'PUT', body })
export const del = (path: string) => api(path, { method: 'DELETE' })
