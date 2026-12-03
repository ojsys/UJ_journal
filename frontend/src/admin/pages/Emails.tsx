import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, del, get, post, put } from '../../api/client'
import type { EmailTemplateDetail, EmailTemplateSummary, Journal } from '../../api/types'
import { ErrorNote, Skeleton, formatDate, useToast } from '../../components/ui'

type ListResponse = { groups: string[]; templates: EmailTemplateSummary[] }

export default function EmailsPage() {
  const [params, setParams] = useSearchParams()
  const { data, isLoading, error } = useQuery({ queryKey: ['email-templates'], queryFn: () => get<ListResponse>('/email-templates/') })
  const selected = params.get('t') ?? data?.templates[0]?.key ?? null
  const scope = params.get('journal') ?? 'all'
  const select = (t: string, j = scope) => setParams(j === 'all' ? { t } : { t, journal: j }, { replace: true })

  if (error instanceof ApiError && error.status === 403) return <div className="card">Only super admins can edit email templates.</div>

  return (
    <>
      <div className="page-head">
        <div><h1>Email templates</h1><p>The automatic emails the system sends. Edit the wording for every journal, or for one.</p></div>
      </div>
      <ErrorNote error={error} />
      <div className="columns">
        <nav className="card" aria-label="Emails" style={{ flex: '0 1 300px', padding: 8, alignSelf: 'flex-start' }}>
          {isLoading && <div style={{ padding: 12 }}><Skeleton /></div>}
          <div className="tpl-list">
            {data?.groups.map((g) => (
              <div key={g}>
                <h3>To {g.toLowerCase()}</h3>
                {data.templates.filter((t) => t.group === g).map((t) => (
                  <button key={t.key} type="button" aria-current={t.key === selected} onClick={() => select(t.key)}>
                    <span>{t.name}</span>
                    <span className="row" style={{ gap: 4 }}>
                      {!t.enabled && <span className="pill pill--neutral">Off</span>}
                      {t.edited && <span className="pill pill--blue">Edited</span>}
                      {t.overrides.map((o) => <span key={o.journal} title={`Custom version for ${o.short_name}`} style={{ width: 8, height: 8, borderRadius: 4, background: o.color }} />)}
                    </span>
                  </button>
                ))}
              </div>
            ))}
          </div>
        </nav>
        {selected && <Editor key={`${selected}:${scope}`} tkey={selected} scope={scope} onScope={(j) => select(selected, j)} />}
      </div>
    </>
  )
}

function Editor({ tkey, scope, onScope }: { tkey: string; scope: string; onScope: (j: string) => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const qs = scope === 'all' ? '' : `?journal=${scope}`
  const { data: t, isLoading, error } = useQuery({ queryKey: ['email-template', tkey, scope], queryFn: () => get<EmailTemplateDetail>(`/email-templates/${tkey}/${qs}`) })
  const { data: journals } = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })
  const [d, setD] = useState<{ subject: string; body: string; enabled: boolean } | null>(null)
  const [fieldErr, setFieldErr] = useState<Record<string, string>>({})
  const body = useRef<HTMLTextAreaElement>(null)
  const lastFocus = useRef<'subject' | 'body'>('body')
  const subjectRef = useRef<HTMLInputElement>(null)

  useEffect(() => { if (t) setD({ subject: t.subject, body: t.body, enabled: t.enabled }) }, [t])

  // Live preview, debounced.
  const [preview, setPreview] = useState<{ subject: string; html: string } | null>(null)
  useEffect(() => {
    if (!d) return
    const h = setTimeout(() => {
      post<{ subject: string; html: string }>(`/email-templates/${tkey}/preview/`, { ...d, journal: scope === 'all' ? null : Number(scope) })
        .then(setPreview).catch(() => {})
    }, 300)
    return () => clearTimeout(h)
  }, [d, tkey, scope])

  const done = (row: EmailTemplateDetail, msg: string) => {
    qc.setQueryData(['email-template', tkey, scope], row)
    qc.invalidateQueries({ queryKey: ['email-templates'] })
    setD({ subject: row.subject, body: row.body, enabled: row.enabled })
    setFieldErr({}); toast(msg)
  }
  const save = useMutation({
    mutationFn: () => put<EmailTemplateDetail>(`/email-templates/${tkey}/${qs}`, d),
    onSuccess: (row) => done(row, 'Template saved'),
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setFieldErr(e.fieldErrors); else toast(e.message, 'error') },
  })
  const reset = useMutation({
    mutationFn: () => del(`/email-templates/${tkey}/${qs}`) as Promise<EmailTemplateDetail>,
    onSuccess: (row) => done(row, scope === 'all' ? 'Back to the built-in wording' : 'This journal now uses the shared version'),
    onError: (e) => toast(e.message, 'error'),
  })
  const test = useMutation({
    mutationFn: () => post<{ sent_to: string }>(`/email-templates/${tkey}/preview/`, { ...d, journal: scope === 'all' ? null : Number(scope), send_test: true }),
    onSuccess: (r) => toast(`Test email sent to ${r.sent_to}`),
    onError: (e) => toast(e.message, 'error'),
  })

  if (isLoading || !d) return <div className="card col-main"><Skeleton lines={6} /></div>
  if (error || !t) return <div className="col-main"><ErrorNote error={error} /></div>

  const dirty = d.subject !== t.subject || d.body !== t.body || d.enabled !== t.enabled
  const insert = (ph: string) => {
    const token = `{${ph}}`
    const el = lastFocus.current === 'subject' ? subjectRef.current : body.current
    const field = lastFocus.current
    const start = el?.selectionStart ?? d[field].length
    const end = el?.selectionEnd ?? start
    const next = d[field].slice(0, start) + token + d[field].slice(end)
    setD({ ...d, [field]: next })
    requestAnimationFrame(() => { el?.focus(); el?.setSelectionRange(start + token.length, start + token.length) })
  }
  const sourceText = {
    default: 'Built-in wording.',
    all: scope === 'all' ? 'Edited for all journals.' : 'Using the version shared by all journals.',
    journal: 'A custom version for this journal only.',
  }[t.source]

  return (
    <form className="col-main" style={{ gap: 16 }} onSubmit={(e) => { e.preventDefault(); save.mutate() }} aria-labelledby="tpl-h">
      <div className="card stack">
        <div className="spread" style={{ alignItems: 'flex-start' }}>
          <div>
            <h2 id="tpl-h">{t.name}</h2>
            <p className="small muted" style={{ margin: '4px 0 0' }}>Sent to {t.to} {t.when}.</p>
          </div>
          <label className="row small" style={{ gap: 8, color: 'var(--ink-2)' }}>Applies to
            <select className="select" style={{ width: 'auto' }} value={scope}
              onChange={(e) => { if (!dirty || confirmLeave()) onScope(e.target.value) }}>
              <option value="all">All journals</option>
              {journals?.map((j) => <option key={j.id} value={String(j.id)}>{j.short_name} only</option>)}
            </select>
          </label>
        </div>
        <div className="small muted">
          {sourceText}
          {t.updated_at && <> Last changed {formatDate(t.updated_at)}{t.updated_by && ` by ${t.updated_by}`}.</>}
        </div>

        <label className="check">
          <input type="checkbox" checked={d.enabled} onChange={(e) => setD({ ...d, enabled: e.target.checked })} />
          Send this email
        </label>
        {!d.enabled && <div className="alert alert--info">While this is off, nobody receives it{scope !== 'all' && ' for this journal'}.</div>}

        <label className="field">Subject
          <input ref={subjectRef} className="input" value={d.subject} aria-invalid={!!fieldErr.subject}
            onFocus={() => { lastFocus.current = 'subject' }} onChange={(e) => setD({ ...d, subject: e.target.value })} />
          {fieldErr.subject && <span className="field__error">{fieldErr.subject}</span>}
        </label>
        <label className="field">Message
          <textarea ref={body} className="textarea mono" rows={14} value={d.body} aria-invalid={!!fieldErr.body}
            onFocus={() => { lastFocus.current = 'body' }} onChange={(e) => setD({ ...d, body: e.target.value })} />
          <span className="field__hint">Plain text. Leave a blank line between paragraphs. A link on its own line becomes a button.</span>
          {fieldErr.body && <span className="field__error">{fieldErr.body}</span>}
        </label>

        <div className="stack" style={{ gap: 8 }}>
          <div className="small" style={{ fontWeight: 500 }}>Insert a placeholder</div>
          <div className="row" style={{ gap: 6 }}>
            {t.placeholders.map((p) => <button key={p} type="button" className="ph-chip" onClick={() => insert(p)}>{`{${p}}`}</button>)}
          </div>
        </div>

        <div className="spread">
          <div className="row">
            {t.source === (scope === 'all' ? 'all' : 'journal') && (
              <button type="button" className="btn btn--sm" disabled={reset.isPending}
                onClick={() => reset.mutate()}>
                {scope === 'all' ? 'Restore built-in wording' : 'Remove custom version'}
              </button>
            )}
            <button type="button" className="btn btn--sm" disabled={test.isPending} onClick={() => test.mutate()}>
              {test.isPending ? 'Sending…' : 'Send me a test'}
            </button>
          </div>
          <button type="submit" className="btn btn--primary" disabled={!dirty || save.isPending}>
            {save.isPending ? 'Saving…' : scope === 'all' ? 'Save for all journals' : 'Save for this journal'}
          </button>
        </div>
      </div>

      <section className="card stack" aria-label="Preview">
        <div className="spread"><h3 style={{ fontSize: 15 }}>Preview</h3><span className="small muted">With sample details</span></div>
        {preview ? (
          <>
            <div className="small"><span className="muted">Subject: </span><strong>{preview.subject}</strong></div>
            <iframe title="Email preview" className="email-frame" sandbox="" srcDoc={preview.html} />
          </>
        ) : <Skeleton />}
      </section>
    </form>
  )
}

function confirmLeave() {
  // A native confirm is acceptable here: it only guards unsaved edits.
  return window.confirm('Discard your unsaved changes?')
}
