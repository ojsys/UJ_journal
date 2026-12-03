import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router'
import { useMutation } from '@tanstack/react-query'
import { ApiError, api } from '../../api/client'
import { Skeleton, TextArea, formatDate, useToast } from '../../components/ui'
import { useSite } from '../hooks'
import type { ThreadMsg } from './types'

/** Narrow centred card for sign-in style pages. */
export function AuthCard({ title, intro, children, foot }: { title: string; intro?: ReactNode; children: ReactNode; foot?: ReactNode }) {
  return (
    <div className="wrap section" style={{ maxWidth: 460 }}>
      <div className="card stack" style={{ padding: 28 }}>
        <div className="stack" style={{ gap: 6 }}><h1 style={{ fontSize: 24 }}>{title}</h1>{intro && <p className="muted">{intro}</p>}</div>
        {children}
      </div>
      {foot && <p className="small muted" style={{ textAlign: 'center', marginTop: 16 }}>{foot}</p>}
    </div>
  )
}

/** Field errors from a 400, plus a page-level message. */
export function useFormErrors() {
  const [errors, setErrors] = useState<Record<string, string>>({})
  const toast = useToast()
  const onError = (e: unknown) => {
    if (e instanceof ApiError && e.status === 400) {
      const f = e.fieldErrors
      setErrors(f)
      toast(f.detail ?? f.non_field_errors ?? (Object.keys(f).length === 1 ? Object.values(f)[0] : 'Check the highlighted fields'), 'error')
    } else toast(e instanceof Error ? e.message : String(e), 'error')
  }
  return { errors, setErrors, onError }
}

/** Where a sign-in or registration should land; reloads so the whole site sees the new session. */
export const go = (url: string) => { window.location.assign(url) }

export const STEPS = ['Submitted', 'Under review', 'Decision', 'Published']

export function Steps({ step, rejected }: { step: number; rejected?: boolean }) {
  return (
    <ol className="steps" aria-label="Progress">
      {STEPS.map((s, i) => {
        const n = i + 1
        const state = n < step || (n === step && step === 4) ? 'done' : n === step ? 'now' : 'todo'
        const label = n === 3 && rejected ? 'Not accepted' : s
        return <li key={s} className={`steps__item is-${state}`} aria-current={state === 'now' ? 'step' : undefined}>{label}</li>
      })}
    </ol>
  )
}

/** A private conversation with the editorial office. */
export function Thread({ messages, path, onSent, intro }: {
  messages: ThreadMsg[]; path: string; onSent: (rows: ThreadMsg[]) => void; intro: string
}) {
  const toast = useToast()
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLOListElement>(null)
  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight }) }, [messages])
  const send = useMutation({
    mutationFn: () => {
      const fd = new FormData(); fd.set('content', text); if (file) fd.set('attachment', file)
      return api<ThreadMsg[]>(path, { method: 'POST', body: fd })
    },
    onSuccess: (rows) => {
      onSent(rows); setText(''); setFile(null); if (fileRef.current) fileRef.current.value = ''
      toast('Sent. The editors have been emailed.')
    },
    onError: (e) => toast(e instanceof ApiError ? Object.values(e.fieldErrors)[0] ?? e.message : String(e), 'error'),
  })
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim() || file) send.mutate() }
  return (
    <section className="card stack" id="messages" aria-label="Messages">
      <div><h2 style={{ fontSize: 18 }}>Messages with the editorial office</h2><p className="small muted" style={{ marginTop: 4 }}>{intro}</p></div>
      <ol ref={listRef} className="stack" aria-live="polite" style={{ listStyle: 'none', margin: 0, padding: 0, gap: 8, maxHeight: 360, overflowY: 'auto' }}>
        {messages.length === 0 && <li className="small muted">No messages yet.</li>}
        {messages.map((m) => (
          <li key={m.id} style={{ display: 'flex', justifyContent: m.mine ? 'flex-end' : 'flex-start' }}>
            <div className={`bubble ${m.mine ? 'bubble--mine' : ''}`}>
              <div className="bubble__who">{m.sender}</div>
              {m.content && <div style={{ whiteSpace: 'pre-wrap' }}>{m.content}</div>}
              {m.attachment_url && <a href={m.attachment_url} target="_blank" rel="noreferrer" style={{ color: 'inherit', fontSize: 13 }}>📎 {m.attachment_name}</a>}
              <div className="bubble__at">{formatDate(m.created_at, true)}</div>
            </div>
          </li>
        ))}
      </ol>
      <form className="stack" style={{ gap: 8 }} onSubmit={submit}>
        <TextArea label="Write to the editors" rows={3} value={text} onChange={(e) => setText(e.target.value)} />
        <div className="spread">
          <label className="small muted">Attach a file (max 10 MB){' '}
            <input ref={fileRef} type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
          <button type="submit" className="btn btn--primary" disabled={send.isPending || (!text.trim() && !file)}>Send</button>
        </div>
      </form>
    </section>
  )
}

export function FilePick({ label, accept, hint, file, onFile, error }: {
  label: string; accept: string; hint: string; file: File | null; onFile: (f: File | null) => void; error?: string
}) {
  const [over, setOver] = useState(false)
  return (
    <div className="field">
      <span className="field__label" style={{ fontWeight: 600, fontSize: 14 }}>{label}</span>
      <label className={`dropzone ${over ? 'is-over' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); onFile(e.dataTransfer.files[0] ?? null) }}>
        {file ? <span><strong>{file.name}</strong> ({(file.size / 1024 / 1024).toFixed(1)} MB). Click to change.</span>
          : <span><strong>Choose a file</strong> or drag it here. {hint}</span>}
        <input type="file" accept={accept} className="sr-only" onChange={(e) => onFile(e.target.files?.[0] ?? null)} />
      </label>
      {error && <span className="field__error">{error}</span>}
    </div>
  )
}

export function SignInPrompt({ next }: { next: string }) {
  return <Link to={`/login/?next=${encodeURIComponent(next)}`}>Sign in</Link>
}

/** Personal pages: send signed-out visitors to sign in, then back here. */
export function RequireUser({ children }: { children: ReactNode }) {
  const { data: site, isLoading } = useSite()
  const loc = useLocation()
  if (isLoading || !site) return <div className="wrap section"><Skeleton /></div>
  if (!site.user) return <Navigate replace to={`/login/?next=${encodeURIComponent(loc.pathname + loc.search)}`} />
  return <>{children}</>
}
