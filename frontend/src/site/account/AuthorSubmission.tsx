import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, csrfToken, get } from '../../api/client'
import { Dialog, Input, TextArea, formatDate, useToast } from '../../components/ui'
import RichText, { RichView } from '../../components/RichText'
import { formatLongDate, useTitle } from '../hooks'
import { PageState } from '../parts'
import { pillFor } from './Dashboard'
import { FilePick, Steps, Thread, useFormErrors } from './parts'
import type { AuthorDetail, ThreadMsg } from './types'

const WORD = /\.(docx?)$/i

export default function AuthorSubmissionPage() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const key = ['me', 'submission', id]
  const { data: s, isLoading, error } = useQuery({ queryKey: key, queryFn: () => get<AuthorDetail>(`/account/submissions/${id}/`) })
  const { data: msgs } = useQuery({ queryKey: ['me', 'thread', id], queryFn: () => get<ThreadMsg[]>(`/account/submissions/${id}/messages/`) })
  const [editing, setEditing] = useState(false)
  useTitle(s?.title)
  if (!s) return <PageState isLoading={isLoading} error={error} />
  const set = (d: AuthorDetail) => { qc.setQueryData(key, d); qc.invalidateQueries({ queryKey: ['me', 'submissions'] }) }

  return (
    <div className="wrap section layout-2">
      <div className="stack" style={{ gap: 20 }}>
        <nav className="crumbs" aria-label="Breadcrumb"><Link to="/dashboard/">My dashboard</Link><span aria-hidden>›</span><span>{s.manuscript_id}</span></nav>
        <div className="stack" style={{ gap: 8 }}>
          <span className="small mono muted">{s.manuscript_id} · <span style={{ color: s.journal.color, fontWeight: 600 }}>{s.journal.short_name}</span></span>
          <h1 style={{ fontSize: 26, lineHeight: 1.25 }}>{s.title}</h1>
          <div className="row" style={{ gap: 10 }}><span className={pillFor(s.status_label)}>{s.status_label}</span>
            <span className="small muted">Submitted {formatLongDate(s.submitted_at)} · updated {formatDate(s.updated_at)}</span></div>
        </div>
        <Steps step={s.step} rejected={s.status === 'rejected'} />

        <StatusNote s={s} />
        {s.revision && <RevisePanel s={s} onDone={set} />}
        {s.fee && !s.fee.settled && s.fee.can_pay && <PayPanel s={s} />}

        {s.reviews && (
          <section className="card stack">
            <h2 style={{ fontSize: 18 }}>Reviewers’ comments</h2>
            {s.reviews.length === 0 && <p className="muted">No written reviews to show.</p>}
            {s.reviews.map((r) => (
              <article key={r.n} className="stack" style={{ gap: 6, paddingTop: 12, borderTop: '1px solid var(--divider)' }}>
                <div className="spread"><strong>Reviewer {r.n}</strong><span className="pill pill--neutral">{r.recommendation}</span></div>
                <RichView html={r.feedback} empty={<p className="small muted">No written comments.</p>} />
                {r.annotated_url && <a className="small" href={r.annotated_url}>Download the reviewer’s annotated copy</a>}
              </article>
            ))}
          </section>
        )}

        <Thread messages={msgs ?? []} path={`/account/submissions/${id}/messages/`}
          intro="Only you and the journal’s editors can read this. Reviewers never see it."
          onSent={(rows) => qc.setQueryData(['me', 'thread', id], rows)} />
      </div>

      <aside className="stack">
        <section className="side-card">
          <h2>Your files</h2>
          {s.files.map((f) => (
            <div key={f.id} className="small" style={{ borderTop: '1px solid var(--divider)', paddingTop: 8 }}>
              <a href={f.url}>Version {f.number}</a> <span className="muted">· {formatDate(f.uploaded_at)}</span>
              {f.notes && <div className="muted">{f.notes}</div>}
            </div>
          ))}
          {s.can_edit && <button type="button" className="btn btn--sm" onClick={() => setEditing(true)}>Edit or replace manuscript</button>}
        </section>
        {s.fee && (
          <section className="side-card">
            <h2>Publication fee</h2>
            <div className="small">{s.fee.amount} · <span className={`pill pill--${s.fee.settled ? 'green' : 'amber'}`}>{s.fee.settled ? 'Settled' : 'Unpaid'}</span></div>
            {!s.fee.settled && !s.fee.can_pay && <p className="small muted">Payable once the manuscript is accepted.</p>}
          </section>
        )}
        {s.cover_letter && <section className="side-card"><h2>Cover letter</h2><RichView html={s.cover_letter} className="small" /></section>}
      </aside>

      {editing && <EditDialog s={s} onClose={() => setEditing(false)} onDone={(d) => { set(d); setEditing(false) }} />}
    </div>
  )
}

function StatusNote({ s }: { s: AuthorDetail }) {
  const text: Record<string, [string, string]> = {
    pending: ['notice--blue', 'The editors have your manuscript and will check it before sending it for review.'],
    preparing: ['notice--blue', 'Your manuscript is being prepared for peer review.'],
    in_review: ['notice--blue', 'Your manuscript is with peer reviewers. Reviews usually take a few weeks.'],
    with_editor: ['notice--blue', 'The reviews are in and the editors are considering them.'],
    revised: ['notice--blue', 'Thanks for your revision. The editors will review it and may send it back to reviewers.'],
    approved: ['notice--green', 'Congratulations, your manuscript has been accepted. It will be scheduled into an issue.'],
    awaiting_payment: ['notice--green', 'Accepted. Publication goes ahead once the fee is settled.'],
    rejected: ['', 'The editors decided not to accept this manuscript. Their email explains why; the reviewers’ comments are below.'],
  }
  if (s.status === 'published') {
    return <div className="notice notice--green">Published.{s.article_url && <> <Link to={s.article_url}>Read the article →</Link></>}</div>
  }
  const t = text[s.status]
  return t ? <div className={`notice ${t[0]}`}>{t[1]}</div> : null
}

function RevisePanel({ s, onDone }: { s: AuthorDetail; onDone: (d: AuthorDetail) => void }) {
  const toast = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [notes, setNotes] = useState('')
  const { errors, setErrors, onError } = useFormErrors()
  const m = useMutation({
    mutationFn: () => { const fd = new FormData(); fd.set('document', file!); fd.set('notes', notes); return api<AuthorDetail>(`/account/submissions/${s.id}/revise/`, { method: 'POST', body: fd }) },
    onSuccess: (d) => { toast('Revision sent to the editors'); onDone(d) }, onError,
  })
  const r = s.revision!
  return (
    <section className="card stack" style={{ borderColor: 'var(--amber)' }}>
      <div><h2 style={{ fontSize: 18 }}>Revisions requested</h2>
        {r.due && <p className="small muted" style={{ marginTop: 4 }}>Please send your revision by <strong>{formatLongDate(r.due)}</strong>.</p>}</div>
      {r.notes && <blockquote style={{ margin: 0, padding: '10px 14px', background: 'var(--surface-2)', borderRadius: 8, whiteSpace: 'pre-wrap', fontSize: 14 }}>{r.notes}</blockquote>}
      <p className="small">Address the reviewers’ comments below, then upload your revised manuscript. Tracked changes help the editors see what moved.</p>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); if (file) m.mutate() }}>
        <FilePick label="Revised manuscript" accept=".doc,.docx" hint="Word, up to 10 MB." file={file} error={errors.document}
          onFile={(f) => { if (f && !WORD.test(f.name)) setErrors({ document: 'Upload a Word document.' }); else setFile(f) }} />
        <TextArea label="What did you change? (optional)" rows={4} value={notes} onChange={(e) => setNotes(e.target.value)}
          hint="A short response to the reviewers helps the editors decide quickly." />
        <div><button className="btn btn--primary" type="submit" disabled={!file || m.isPending}>Send revision</button></div>
      </form>
    </section>
  )
}

function PayPanel({ s }: { s: AuthorDetail }) {
  return (
    <section className="card stack" style={{ borderColor: 'var(--green)' }}>
      <h2 style={{ fontSize: 18 }}>Pay the publication fee</h2>
      <p className="small">{s.fee!.amount}. You’ll pay securely on Paystack and come straight back here.</p>
      <form method="post" action={s.fee!.pay_url}>
        <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken()} />
        <button className="btn btn--primary" type="submit">Pay now</button>
      </form>
    </section>
  )
}

function EditDialog({ s, onClose, onDone }: { s: AuthorDetail; onClose: () => void; onDone: (d: AuthorDetail) => void }) {
  const toast = useToast()
  const [title, setTitle] = useState(s.title)
  const [cover, setCover] = useState(s.cover_letter)
  const [file, setFile] = useState<File | null>(null)
  const { errors, setErrors, onError } = useFormErrors()
  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData(); fd.set('title', title); fd.set('cover_letter', cover); if (file) fd.set('document', file)
      return api<AuthorDetail>(`/account/submissions/${s.id}/`, { method: 'PATCH', body: fd })
    },
    onSuccess: (d) => { toast('Saved'); onDone(d) }, onError,
  })
  return (
    <Dialog title="Edit your submission" onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        <Input label="Title" required value={title} error={errors.title} onChange={(e) => setTitle(e.target.value)} />
        <RichText label="Cover letter" value={cover} onChange={setCover} minHeight={140} maxWords={800} />
        <FilePick label="Replace the manuscript (optional)" accept=".doc,.docx" hint="Adds a new version; the old one is kept." file={file} error={errors.document}
          onFile={(f) => { if (f && !WORD.test(f.name)) setErrors({ document: 'Upload a Word document.' }); else setFile(f) }} />
        <div className="form-actions"><button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn--primary" type="submit" disabled={m.isPending}>Save</button></div>
      </form>
    </Dialog>
  )
}
