import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, get } from '../../api/client'
import { formatDate, useToast } from '../../components/ui'
import RichText, { RichView, richTextLength } from '../../components/RichText'
import { formatLongDate, useTitle } from '../hooks'
import { PageState } from '../parts'
import { FilePick, Thread, useFormErrors } from './parts'
import type { ReviewDetail, ReviewRow } from './types'

/** One review: for a signed-in reviewer, or a guest via their link. */
export default function ReviewPage({ guest = false }: { guest?: boolean }) {
  const { pk = '', access = '' } = useParams()
  const base = guest ? `/guest/review/${pk}/${access}/` : `/account/reviews/${pk}/`
  const qc = useQueryClient()
  const key = ['review', base]
  const { data: r, isLoading, error } = useQuery({ queryKey: key, queryFn: () => get<ReviewDetail>(base) })
  useTitle(r ? `Review ${r.manuscript_id}` : 'Review')
  if (!r) return <PageState isLoading={isLoading} error={error} />
  const done = r.status === 'completed'
  return (
    <div className="wrap section layout-2">
      <div className="stack" style={{ gap: 20 }}>
        <nav className="crumbs" aria-label="Breadcrumb">
          {guest ? r.home_url && <Link to={r.home_url}>Your reviews</Link> : <Link to="/dashboard/">My dashboard</Link>}
          <span aria-hidden>›</span><span>{r.manuscript_id}</span>
        </nav>
        <div className="stack" style={{ gap: 8 }}>
          <span className="small mono muted">{r.manuscript_id} · <span style={{ color: r.journal.color, fontWeight: 600 }}>{r.journal.name}</span></span>
          <h1 style={{ fontSize: 26, lineHeight: 1.25 }}>{r.title}</h1>
          <span className="small muted">{done ? `You sent your review on ${formatLongDate(r.completed_at)}. Thank you.`
            : <>Please send your review by <strong>{formatLongDate(r.due)}</strong>{r.overdue && <span className="pill pill--red" style={{ marginLeft: 6 }}>Overdue</span>}</>}</span>
        </div>

        {r.notes && <div className="notice notice--blue"><strong>Note from the editors</strong><p style={{ whiteSpace: 'pre-wrap', marginTop: 4 }}>{r.notes}</p></div>}

        {done ? (
          <section className="card stack">
            <h2 style={{ fontSize: 18 }}>Your review</h2>
            <span className="pill pill--neutral" style={{ alignSelf: 'flex-start' }}>{r.recommendation}</span>
            <RichView html={r.feedback} />
            {r.certificate_url && <div><a className="btn btn--sm" href={r.certificate_url}>Download your reviewer certificate</a></div>}
            {r.annotated_name && <span className="small muted">Annotated file: {r.annotated_name}</span>}
          </section>
        ) : <ReviewForm r={r} base={base} onDone={(d) => qc.setQueryData(key, d)} />}

        <Thread messages={r.messages} path={`${base}messages/`}
          intro="Questions about the manuscript? Only you and the journal’s editors can read this; the author never sees it."
          onSent={(rows) => qc.setQueryData(key, { ...r, messages: rows })} />
      </div>

      <aside className="stack">
        <section className="side-card">
          <h2>Manuscript</h2>
          <p className="small muted">An anonymised copy, with the author’s name removed. Please don’t try to identify the author.</p>
          {r.files.length === 0 && <span className="small">The editors haven’t uploaded the copy yet.</span>}
          {r.files.map((f, i) => (
            <a key={f.id} className={`btn ${i === 0 ? 'btn--primary' : ''} btn--sm`} href={f.url}>
              Download{r.files.length > 1 ? ` version ${f.number}` : ' the manuscript'}</a>
          ))}
        </section>
        <section className="side-card">
          <h2>How to review</h2>
          <ol className="small" style={{ margin: 0, paddingLeft: 18 }}>
            <li>Read the manuscript in full.</li>
            <li>Judge originality, method, evidence and clarity.</li>
            <li>Write comments the author can act on. They’re shared without your name.</li>
            <li>Optionally attach the manuscript with your tracked changes.</li>
          </ol>
        </section>
      </aside>
    </div>
  )
}

function ReviewForm({ r, base, onDone }: { r: ReviewDetail; base: string; onDone: (d: ReviewDetail) => void }) {
  const toast = useToast()
  const qc = useQueryClient()
  const [rec, setRec] = useState('')
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const { errors, setErrors, onError } = useFormErrors()
  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData(); fd.set('recommendation', rec); fd.set('feedback', text); if (file) fd.set('annotated', file)
      return api<ReviewDetail>(base, { method: 'POST', body: fd })
    },
    onSuccess: (d) => { toast('Review sent. Thank you!'); qc.invalidateQueries({ queryKey: ['me', 'reviews'] }); onDone(d); window.scrollTo(0, 0) },
    onError,
  })
  return (
    <form className="card stack" onSubmit={(e) => { e.preventDefault(); if (window.confirm('Send your review? You can’t change it afterwards.')) m.mutate() }}>
      <h2 style={{ fontSize: 18 }}>Your review</h2>
      <fieldset className="stack" style={{ border: 0, padding: 0, margin: 0, gap: 8 }}>
        <legend style={{ fontWeight: 600, fontSize: 14, marginBottom: 8 }}>Recommendation</legend>
        <div className="grid-2">
          {r.choices.map((c) => (
            <label key={c.value} className="choice"><input type="radio" name="rec" value={c.value} checked={rec === c.value} onChange={() => setRec(c.value)} /> {c.label}</label>
          ))}
        </div>
        {errors.recommendation && <span className="field__error">{errors.recommendation}</span>}
      </fieldset>
      <RichText label="Comments for the author and editors" required value={text} error={errors.feedback} minChars={50} minHeight={260}
        toolbar="full" placeholder="Summary of the paper, main strengths and weaknesses, then specific points by section…"
        hint="Shared with the author without your name. Headings and numbered lists help authors respond point by point."
        onChange={setText} />
      <FilePick label="Annotated manuscript (optional)" accept=".doc,.docx,.pdf" hint="Word or PDF, up to 20 MB." file={file} error={errors.annotated}
        onFile={(f) => { if (f && f.size > 20 * 1024 * 1024) setErrors({ annotated: 'The file must be 20 MB or smaller.' }); else setFile(f) }} />
      <p className="small muted" style={{ margin: 0 }}>If you annotate in Word, we remove your name from the file’s properties before the author sees it.</p>
      <div><button className="btn btn--primary" type="submit" disabled={!rec || richTextLength(text) < 50 || m.isPending}>{m.isPending ? 'Sending…' : 'Send review'}</button></div>
    </form>
  )
}

export function GuestHomePage() {
  const { token = '' } = useParams()
  useTitle('Your reviews')
  const { data, isLoading, error } = useQuery({
    queryKey: ['guest', token],
    queryFn: () => get<{ expired: boolean; name: string; assignments?: ReviewRow[] }>(`/guest/${token}/`),
  })
  if (!data) return <PageState isLoading={isLoading} error={error} />
  if (data.expired) {
    return <div className="wrap section" style={{ maxWidth: 640 }}><div className="card stack">
      <h1 style={{ fontSize: 24 }}>This invitation has expired</h1>
      <p>Please contact the editorial office and we’ll send you a new link.</p></div></div>
  }
  const rows = data.assignments ?? []
  return (
    <div className="wrap section stack" style={{ maxWidth: 820 }}>
      <div><h1>Hello {data.name}</h1><p className="muted" style={{ marginTop: 4 }}>Thank you for reviewing for us. Keep this link: it’s how you get back here without an account.</p></div>
      {rows.length === 0 ? <div className="card empty">No manuscripts are waiting for you.</div> : (
        <div className="stack" style={{ gap: 10 }}>
          {rows.map((a) => (
            <Link key={a.id} to={a.url} className="card" style={{ textDecoration: 'none', color: 'var(--ink)', display: 'flex', flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12, textAlign: 'left' }}>
              <span className="stack" style={{ gap: 2 }}><strong>{a.title}</strong>
                <span className="small muted">{a.manuscript_id} · {a.journal.short_name} · {a.status === 'active' ? `due ${formatDate(a.due)}` : `sent ${formatDate(a.completed_at)}`}</span></span>
              <span className={`pill pill--${a.status === 'completed' ? 'green' : a.overdue ? 'red' : 'amber'}`}>{a.status === 'completed' ? 'Submitted' : a.overdue ? 'Overdue' : 'To review'}</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
