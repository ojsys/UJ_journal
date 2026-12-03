import {
  createContext, useCallback, useContext, useEffect, useId, useRef, useState,
  type ReactNode, type InputHTMLAttributes, type TextareaHTMLAttributes, type SelectHTMLAttributes,
} from 'react'
import { useQuery } from '@tanstack/react-query'
import { get } from '../api/client'
import type { UserLite } from '../api/types'

/* ------------------------------------------------------------------ icons */

export const PlusIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
)

export const BookIcon = ({ color = '#FFFFFF', size = 24 }: { color?: string; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.6"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M2 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H2z" />
    <path d="M22 4h-7a3 3 0 0 0-3 3v13a2 2 0 0 1 2-2h8z" />
  </svg>
)

export const UploadIcon = () => (
  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#556070" strokeWidth="1.8"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M12 15V3" /><path d="m7 8 5-5 5 5" /><path d="M5 21h14" />
  </svg>
)

/* ------------------------------------------------------------------ form */

type FieldProps = { label: ReactNode; hint?: ReactNode; error?: string; className?: string }

export function Input({ label, hint, error, className, ...rest }: FieldProps & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId()
  return (
    <label className={`field ${className ?? ''}`} htmlFor={id}>
      {label}
      <input id={id} className="input" aria-invalid={!!error} {...rest} />
      {hint && <span className="field__hint">{hint}</span>}
      {error && <span className="field__error">{error}</span>}
    </label>
  )
}

export function TextArea({ label, hint, error, className, ...rest }: FieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId()
  return (
    <label className={`field ${className ?? ''}`} htmlFor={id}>
      {label}
      <textarea id={id} className="textarea" aria-invalid={!!error} {...rest} />
      {hint && <span className="field__hint">{hint}</span>}
      {error && <span className="field__error">{error}</span>}
    </label>
  )
}

export function Select({ label, hint, error, className, children, ...rest }: FieldProps & SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId()
  return (
    <label className={`field ${className ?? ''}`} htmlFor={id}>
      {label}
      <select id={id} className="select" {...rest}>{children}</select>
      {hint && <span className="field__hint">{hint}</span>}
      {error && <span className="field__error">{error}</span>}
    </label>
  )
}

/* ---------------------------------------------------------------- status */

const PILL: Record<string, string> = {
  Published: 'green', Active: 'green', Ready: 'blue', Draft: 'amber', 'Missing PDF': 'amber',
  Invited: 'amber', Deactivated: 'neutral', Hidden: 'neutral',
}

export function StatusPill({ status }: { status: string }) {
  return <span className={`pill pill--${PILL[status] ?? 'neutral'}`}>{status}</span>
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="stack" aria-busy="true" aria-label="Loading">
      {Array.from({ length: lines }, (_, i) => <div key={i} className="skeleton" style={{ width: `${90 - i * 12}%` }} />)}
    </div>
  )
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null
  return <div className="alert alert--error" role="alert">{error instanceof Error ? error.message : String(error)}</div>
}

/* ---------------------------------------------------------------- toasts */

type Toast = { id: number; text: string; kind: 'ok' | 'error' }
const ToastCtx = createContext<(text: string, kind?: Toast['kind']) => void>(() => {})

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const push = useCallback((text: string, kind: Toast['kind'] = 'ok') => {
    const id = Date.now() + Math.random()
    setToasts((t) => [...t, { id, text, kind }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === 'error' ? 7000 : 3500)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toast-stack" role="status" aria-live="polite">
        {toasts.map((t) => <div key={t.id} className={`toast ${t.kind === 'error' ? 'toast--error' : ''}`}>{t.text}</div>)}
      </div>
    </ToastCtx.Provider>
  )
}

export const useToast = () => useContext(ToastCtx)

/* ---------------------------------------------------------------- dialog */

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null
    ref.current?.querySelector<HTMLElement>('input, select, textarea, button')?.focus()
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('keydown', onKey); prev?.focus() }
  }, [onClose])
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="dialog" role="dialog" aria-modal="true" aria-label={title} ref={ref}>
        <h2>{title}</h2>
        {children}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------ user picker */

/** Search accounts by name/email and collect a list of picked users. */
export function UserPicker({ label, value, onChange }: {
  label: string; value: UserLite[]; onChange: (users: UserLite[]) => void
}) {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const id = useId()
  const term = q.trim()
  const { data = [] } = useQuery({
    queryKey: ['user-search', term],
    queryFn: () => get<UserLite[]>(`/users/?q=${encodeURIComponent(term)}`),
    enabled: term.length >= 2,
  })
  const options = data.filter((u) => !value.some((v) => v.id === u.id)).slice(0, 8)
  const pick = (u: UserLite) => { onChange([...value, u]); setQ(''); setOpen(false) }

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {value.length > 0 && (
        <div className="chips">
          {value.map((u) => (
            <span className="chip" key={u.id}>{u.name}
              <button type="button" aria-label={`Remove ${u.name}`} onClick={() => onChange(value.filter((v) => v.id !== u.id))}>×</button>
            </span>
          ))}
        </div>
      )}
      <div className="combo">
        <input
          id={id} className="input" type="text" value={q} placeholder="Search users by name or email"
          role="combobox" aria-expanded={open && options.length > 0} aria-controls={`${id}-list`} autoComplete="off"
          onChange={(e) => { setQ(e.target.value); setOpen(true); setActive(0) }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, options.length - 1)) }
            if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
            if (e.key === 'Enter' && options[active]) { e.preventDefault(); pick(options[active]) }
          }}
        />
        {open && options.length > 0 && (
          <ul className="combo__list" id={`${id}-list`} role="listbox">
            {options.map((u, i) => (
              <li key={u.id} role="option" aria-selected={i === active}>
                <button type="button" data-active={i === active} onMouseDown={(e) => { e.preventDefault(); pick(u) }}>
                  <span style={{ fontWeight: 600 }}>{u.name}</span>
                  <span className="muted small">{u.email}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

/* -------------------------------------------------------------- helpers */

export function initials(name: string): string {
  const words = name.replace(/\./g, ' ').split(/\s+/).filter(Boolean)
    .filter((w) => !/^(prof|professor|dr|mr|mrs|ms|miss|rev)$/i.test(w))
  if (!words.length) return '?'
  return (words.length === 1 ? words[0][0] : words[0][0] + words[words.length - 1][0]).toUpperCase()
}

export function formatDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return '—'
  const d = new Date(iso)
  const date = d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
  return withTime ? `${date}, ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}` : date
}

/* ------------------------------------------------------------- tag input */

/** Free-text tags: type and press Enter or comma; suggestions from ``options``. */
export function TagInput({ label, value, onChange, options = [], placeholder }: {
  label: string; value: string[]; onChange: (tags: string[]) => void; options?: string[]; placeholder?: string
}) {
  const [text, setText] = useState('')
  const id = useId()
  const add = (raw: string) => {
    const t = raw.trim().replace(/,$/, '').trim()
    if (t && !value.some((v) => v.toLowerCase() === t.toLowerCase())) onChange([...value, t])
    setText('')
  }
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {value.length > 0 && (
        <div className="chips">
          {value.map((t) => (
            <span className="chip" key={t}>{t}
              <button type="button" aria-label={`Remove ${t}`} onClick={() => onChange(value.filter((v) => v !== t))}>×</button>
            </span>
          ))}
        </div>
      )}
      <input id={id} className="input" list={`${id}-opts`} value={text} placeholder={placeholder ?? 'Type and press Enter'}
        onChange={(e) => { if (e.target.value.endsWith(',')) add(e.target.value); else setText(e.target.value) }}
        onKeyDown={(e) => {
          if (e.key === 'Enter') { e.preventDefault(); add(text) }
          if (e.key === 'Backspace' && !text && value.length) onChange(value.slice(0, -1))
        }}
        onBlur={() => text && add(text)} />
      <datalist id={`${id}-opts`}>{options.filter((o) => !value.includes(o)).map((o) => <option key={o} value={o} />)}</datalist>
    </div>
  )
}
