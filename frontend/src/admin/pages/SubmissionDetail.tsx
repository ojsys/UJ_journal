import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, get, post } from '../../api/client'
import type { MessageThread, ReviewAssignment, ReviewerOption, SubmissionDetailData, ThreadMessage } from '../../api/types'
import { Dialog, ErrorNote, Skeleton, TextArea, formatDate, useToast } from '../../components/ui'
import { RichView } from '../../components/RichText'
import ProofPanel from '../../components/Proof'
import { SUB_PILL } from './Submissions'

type Decision = 'revise' | 'accept' | 'reject' | 'new_round'

export default function SubmissionDetailPage() {
  const { id } = useParams()
  const qc = useQueryClient()
  const key = ['submission', id]
  const { data: s, isLoading, error } = useQuery({ queryKey: key, queryFn: () => get<SubmissionDetailData>(`/submissions/${id}/`) })
  const [dialog, setDialog] = useState<null | 'copy' | 'assign' | 'production' | 'waive' | Decision>(null)
  const set = (d: SubmissionDetailData) => { qc.setQueryData(key, d); qc.invalidateQueries({ queryKey: ['submissions'] }); qc.invalidateQueries({ queryKey: ['dashboard'] }) }

  if (isLoading) return <div className="card"><Skeleton lines={8} /></div>
  if (error || !s) return <ErrorNote error={error} />

  const reviewsIn = s.assignments.filter((a) => a.status === 'completed').length
  const live = s.assignments.filter((a) => a.status !== 'declined')

  return (
    <>
      <div className="small"><Link to="/console/submissions">← Submissions</Link></div>
      <div className="page-head" style={{ alignItems: 'flex-start' }}>
        <div>
          <div className="row" style={{ gap: 8 }}>
            <span className="mono small muted">{s.manuscript_id}</span>
            <span style={{ color: s.journal.color, fontWeight: 600 }} className="small">{s.journal.short_name}</span>
            <span className={`pill pill--${SUB_PILL[s.status_label] ?? 'neutral'}`}>{s.status_label}</span>
            {s.round && <span className="small muted">Round {s.round}</span>}
          </div>
          <h1 style={{ marginTop: 6 }}>{s.title}</h1>
          <p>{s.author.name}{s.author.affiliation && `, ${s.author.affiliation}`} · <a href={`mailto:${s.author.email}`}>{s.author.email}</a> · submitted {formatDate(s.submitted_at)}</p>
        </div>
      </div>

      <NextStep s={s} onAction={setDialog} />

      <div className="columns">
        <div className="col-main" style={{ gap: 16 }}>
          <Section title="Reviews" aside={
            <span className="small muted">{reviewsIn} of {live.length} in · aim for {s.reviewers_target}</span>}>
            {s.assignments.length === 0 && <p className="small muted" style={{ margin: 0 }}>
              {s.has_review_copy ? 'No reviewers yet.' : 'Upload a de-identified review copy, then assign reviewers.'}</p>}
            {s.assignments.map((a) => <AssignmentRow key={a.id} a={a} onChange={set} />)}
            {s.actions.assign && (
              <div><button type="button" className="btn" onClick={() => setDialog('assign')}>Assign reviewer</button></div>
            )}
          </Section>

          <Section title="Decision">
            <div className="row">
              {s.reviews_short > 0 && (s.actions.accept || s.actions.request_revision) && <p className="small muted" style={{ margin: 0, flexBasis: '100%' }}>
                {s.reviews_short} more review{s.reviews_short === 1 ? ' is' : 's are'} needed before you can accept or request revisions.</p>}
              {s.actions.accept && <button type="button" className="btn btn--success" disabled={s.reviews_short > 0} onClick={() => setDialog('accept')}>Accept</button>}
              {s.actions.request_revision && <button type="button" className="btn" disabled={s.reviews_short > 0} onClick={() => setDialog('revise')}>Request revisions</button>}
              {s.actions.new_round && <button type="button" className="btn" onClick={() => setDialog('new_round')}>Send for another round</button>}
              {s.actions.share_reviews && <ShareButton id={s.id} />}
              {s.actions.reject && <button type="button" className="btn btn--danger" onClick={() => setDialog('reject')}>Reject</button>}
            </div>
            {!Object.entries(s.actions).some(([k, v]) => v && ['accept', 'request_revision', 'new_round', 'share_reviews', 'reject'].includes(k)) &&
              <p className="small muted" style={{ margin: 0 }}>No decision is open at this stage.</p>}
            {s.status === 'revision_requested' && <p className="small muted" style={{ margin: 0 }}>Waiting for the author to upload a revised manuscript.</p>}
          </Section>

          {s.cover_letter && (
            <Section title="Cover letter"><RichView html={s.cover_letter} /></Section>
          )}

          <Messages id={s.id} />

          <Section title="Activity">
            {s.log.length === 0 && <p className="small muted" style={{ margin: 0 }}>No activity yet.</p>}
            <ol className="stack" style={{ listStyle: 'none', margin: 0, padding: 0, gap: 0 }}>
              {s.log.map((l, i) => (
                <li key={i} className="spread small" style={{ padding: '8px 0', borderTop: i ? '1px solid var(--divider)' : 0, flexWrap: 'nowrap' }}>
                  <span><strong>{l.action}</strong> <span className="muted">· {l.by}</span></span>
                  <span className="muted" style={{ whiteSpace: 'nowrap' }}>{formatDate(l.at)}</span>
                </li>
              ))}
            </ol>
          </Section>
        </div>

        <div className="col-side" style={{ gap: 16 }}>
          <Section title="Files">
            {s.original_url && <a href={s.original_url} className="small">Author’s original upload</a>}
            {s.versions.map((v) => (
              <div key={v.id} className="small" style={{ borderTop: '1px solid var(--divider)', paddingTop: 8 }}>
                <a href={v.url}>Version {v.number}</a>{' '}
                {v.is_review_copy && <span className="pill pill--blue">Review copy</span>}
                {v.is_final && <span className="pill pill--green">Final</span>}
                <div className="muted">{v.uploaded_by} · {formatDate(v.uploaded_at)}{v.notes && ` · ${v.notes}`}</div>
              </div>
            ))}
            {s.actions.upload_review_copy && (
              <button type="button" className="btn btn--sm" onClick={() => setDialog('copy')}>
                {s.has_review_copy ? 'Upload new review copy' : 'Upload review copy'}
              </button>
            )}
            <p className="small muted" style={{ margin: 0 }}>Reviewers only ever receive review copies, never the original.</p>
          </Section>

          {(s.fee.amount || s.fee.processing || s.fee.payments.length > 0) && (
            <Section title="Fees">
              {s.fee.processing && <FeeLine label="Processing fee" amount={s.fee.processing.amount} settled={s.fee.processing.settled} />}
              {(s.fee.amount || s.fee.settled) && <FeeLine label="Publication fee" amount={s.fee.amount ?? ''} settled={s.fee.settled} />}
              {s.fee.payments.map((p, i) => <div key={i} className="small muted">{p.kind}: {p.status} · {p.amount} · {formatDate(p.at)}</div>)}
              {s.actions.waive_fee && <button type="button" className="btn btn--sm" onClick={() => setDialog('waive')}>Waive {unpaidProcessing(s) ? 'processing' : 'publication'} fee</button>}
            </Section>
          )}

          {(s.article || s.actions.send_to_production) && (
            <Section title="Production">
              {s.article ? (
                <div className="small">
                  <strong>{s.article.issue ?? 'No issue'}</strong> · {s.article.status === 'published' ? 'Published' : 'Draft article'}
                  <div style={{ marginTop: 6 }}>
                    {s.article.status === 'published'
                      ? <a href={`/articles/${s.article.id}/`}>View article ↗</a>
                      : <Link to={`/console/issues?journal=${s.journal.id}&issue=${s.article.issue_id}`}>Open the issue to add the PDF →</Link>}
                  </div>
                  <div style={{ marginTop: 10 }}><ProofPanel articleId={s.article.id} proof={s.article.proof} onChange={(proof) => set({ ...s, article: { ...s.article!, proof } })} /></div>
                </div>
              ) : (
                <button type="button" className="btn btn--primary btn--sm" onClick={() => setDialog('production')}>Send to production</button>
              )}
            </Section>
          )}
        </div>
      </div>

      {dialog === 'copy' && <ReviewCopyDialog id={s.id} onDone={set} onClose={() => setDialog(null)} />}
      {dialog === 'assign' && <AssignDialog s={s} onDone={set} onClose={() => setDialog(null)} />}
      {dialog === 'production' && <ProductionDialog s={s} onDone={set} onClose={() => setDialog(null)} />}
      {dialog === 'waive' && <WaiveDialog id={s.id} name={unpaidProcessing(s) ? 'processing' : 'publication'} onDone={set} onClose={() => setDialog(null)} />}
      {(dialog === 'revise' || dialog === 'accept' || dialog === 'reject' || dialog === 'new_round') &&
        <DecisionDialog s={s} decision={dialog} onDone={set} onClose={() => setDialog(null)} />}
    </>
  )
}

function Section({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="card stack" aria-label={title}>
      <div className="spread"><h2 style={{ fontSize: 16 }}>{title}</h2>{aside}</div>
      {children}
    </section>
  )
}

const unpaidProcessing = (s: SubmissionDetailData) => !!s.fee.processing && !s.fee.processing.settled

function FeeLine({ label, amount, settled }: { label: string; amount: string; settled: boolean }) {
  return <div className="spread small"><span>{label}{amount && ` · ${amount}`}</span><span className={`pill pill--${settled ? 'green' : 'amber'}`}>{settled ? 'Settled' : 'Unpaid'}</span></div>
}

/** One line telling the editor what the manuscript is waiting for. */
function NextStep({ s, onAction }: { s: SubmissionDetailData; onAction: (d: 'copy' | 'assign' | 'production' | 'accept') => void }) {
  const live = s.assignments.filter((a) => a.status !== 'declined')
  const inCount = live.filter((a) => a.status === 'completed').length
  let text = ''; let cta: ReactNode = null
  if (unpaidProcessing(s) && s.status !== 'rejected') {
    text = 'Waiting for the author to pay the processing fee. Review can start once it’s paid or waived.'
  } else if (!s.has_review_copy && s.actions.upload_review_copy) {
    text = 'Desk check: read the original, then upload a copy with the author’s name and affiliation removed.'
    cta = <button type="button" className="btn btn--primary btn--sm" onClick={() => onAction('copy')}>Upload review copy</button>
  } else if (s.actions.assign && live.length < s.reviewers_target) {
    text = `Assign ${s.reviewers_target - live.length} more reviewer${s.reviewers_target - live.length === 1 ? '' : 's'}.`
    cta = <button type="button" className="btn btn--primary btn--sm" onClick={() => onAction('assign')}>Assign reviewer</button>
  } else if (s.status === 'in_review' && inCount < live.length) {
    text = `Waiting for ${live.length - inCount} review${live.length - inCount === 1 ? '' : 's'}.`
  } else if (s.actions.accept || s.actions.request_revision) {
    text = 'All reviews are in. Read them and make a decision.'
  } else if (s.status === 'awaiting_payment') {
    text = 'Waiting for the author to pay the publication fee.'
  } else if (s.actions.send_to_production) {
    text = 'Accepted. Add it to an issue to start production.'
    cta = <button type="button" className="btn btn--primary btn--sm" onClick={() => onAction('production')}>Send to production</button>
  }
  if (!text) return null
  return <div className="alert alert--info spread" role="status"><span>{text}</span>{cta}</div>
}

function AssignmentRow({ a, onChange }: { a: ReviewAssignment; onChange: (d: SubmissionDetailData) => void }) {
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const remind = useMutation({
    mutationFn: () => post<{ sent_to: string }>(`/assignments/${a.id}/remind/`),
    onSuccess: (r) => toast(`Reminder sent to ${r.sent_to}`), onError: (e) => toast(e.message, 'error'),
  })
  const withdraw = useMutation({
    mutationFn: () => post<SubmissionDetailData>(`/assignments/${a.id}/withdraw/`),
    onSuccess: (d) => { onChange(d); toast(`${a.name} withdrawn`) }, onError: (e) => toast(e.message, 'error'),
  })
  const [confirming, setConfirming] = useState(false)
  return (
    <div style={{ borderTop: '1px solid var(--divider)', paddingTop: 12, opacity: a.status === 'declined' ? 0.6 : 1 }}>
      <div className="spread" style={{ alignItems: 'flex-start' }}>
        <div>
          <strong>{a.name}</strong> {a.kind === 'guest' && <span className="small muted">· guest</span>}
          {a.round && <span className="small muted"> · round {a.round}</span>}
          <div className="small muted">
            Assigned {formatDate(a.assigned_at)}
            {a.status === 'active' && <> · due {formatDate(a.due_at)}</>}
            {a.completed_at && <> · returned {formatDate(a.completed_at)}</>}
          </div>
        </div>
        <div className="row" style={{ gap: 6 }}>
          {a.overdue && <span className="pill pill--red">Overdue</span>}
          {a.status === 'completed'
            ? <span className="pill pill--green">{a.recommendation_label || 'Review in'}</span>
            : <span className="pill pill--neutral">{a.status_label}</span>}
        </div>
      </div>
      {a.status === 'completed' && (
        <div style={{ marginTop: 8 }}>
          <button type="button" className="btn btn--link btn--sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide review' : 'Read review'}</button>
          {a.amended_document_url && <a className="small" style={{ marginLeft: 12 }} href={a.amended_document_url}>Annotated manuscript</a>}
          {open && <div style={{ marginTop: 8 }}><RichView html={a.feedback} empty={<p className="small muted" style={{ margin: 0 }}>No written feedback.</p>} /></div>}
        </div>
      )}
      {a.status === 'active' && (
        <div className="row" style={{ gap: 8, marginTop: 8 }}>
          <button type="button" className="btn btn--sm" disabled={remind.isPending} onClick={() => remind.mutate()}>Send reminder</button>
          {confirming
            ? <><span className="small">Withdraw this reviewer?</span>
              <button type="button" className="btn btn--sm btn--danger" disabled={withdraw.isPending} onClick={() => withdraw.mutate()}>Withdraw</button>
              <button type="button" className="btn btn--sm" onClick={() => setConfirming(false)}>Keep</button></>
            : <button type="button" className="btn btn--link btn--sm" onClick={() => setConfirming(true)}>Withdraw</button>}
        </div>
      )}
    </div>
  )
}

function ShareButton({ id }: { id: number }) {
  const toast = useToast()
  const qc = useQueryClient()
  const [confirm, setConfirm] = useState(false)
  const share = useMutation({
    mutationFn: () => post<{ message: string }>(`/submissions/${id}/share-reviews/`),
    onSuccess: (r) => { toast(r.message); setConfirm(false); qc.invalidateQueries({ queryKey: ['submission', String(id)] }) },
    onError: (e) => toast(e.message, 'error'),
  })
  if (!confirm) return <button type="button" className="btn" onClick={() => setConfirm(true)}>Share reviews with author</button>
  return (
    <Dialog title="Share reviews with the author" onClose={() => setConfirm(false)}>
      <p className="small">The author gets an email with each reviewer’s recommendation and comments. Reviewer names are not included.</p>
      <div className="form-actions">
        <button type="button" className="btn" onClick={() => setConfirm(false)}>Cancel</button>
        <button type="button" className="btn btn--primary" disabled={share.isPending} onClick={() => share.mutate()}>Send to author</button>
      </div>
    </Dialog>
  )
}

function ReviewCopyDialog({ id, onDone, onClose }: { id: number; onDone: (d: SubmissionDetailData) => void; onClose: () => void }) {
  const toast = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [notes, setNotes] = useState('')
  const [err, setErr] = useState('')
  const up = useMutation({
    mutationFn: () => { const fd = new FormData(); fd.append('document', file!); fd.append('notes', notes); return post<SubmissionDetailData>(`/submissions/${id}/review-copy/`, fd) },
    onSuccess: (d) => { onDone(d); toast('Review copy uploaded'); onClose() },
    onError: (e) => setErr(e instanceof ApiError ? (e.fieldErrors.document ?? e.message) : String(e)),
  })
  return (
    <Dialog title="Upload review copy" onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); if (file) up.mutate() }}>
        <p className="small" style={{ margin: 0 }}>Remove the author’s name, affiliation and acknowledgements from the manuscript first. Reviewers download this file.</p>
        <label className="field">File (Word or PDF, up to 20 MB)
          <input type="file" className="input" accept=".doc,.docx,.pdf" required onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        <TextArea label="Note (optional)" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        {err && <div className="alert alert--error">{err}</div>}
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn btn--primary" disabled={!file || up.isPending}>{up.isPending ? 'Uploading…' : 'Upload'}</button>
        </div>
      </form>
    </Dialog>
  )
}

function AssignDialog({ s, onDone, onClose }: { s: SubmissionDetailData; onDone: (d: SubmissionDetailData) => void; onClose: () => void }) {
  const toast = useToast()
  const { data: options, isLoading } = useQuery({ queryKey: ['reviewer-options', s.id], queryFn: () => get<ReviewerOption[]>(`/submissions/${s.id}/reviewer-options/`) })
  const [q, setQ] = useState('')
  const [pick, setPick] = useState<ReviewerOption | null>(null)
  const [notes, setNotes] = useState('')
  const [blinded, setBlinded] = useState(true)
  const [warning, setWarning] = useState('')
  const assign = useMutation({
    mutationFn: (override: boolean) => post<SubmissionDetailData>(`/submissions/${s.id}/reviewers/`, { reviewer: pick!.key, notes, blinded, override }),
    onSuccess: (d) => {
      onDone(d)
      toast(d.email_sent === false ? `${pick!.name} assigned, but the email didn’t send. Use “Send reminder”.` : `${pick!.name} assigned and emailed`, d.email_sent === false ? 'error' : 'ok')
      onClose()
    },
    onError: (e) => {
      if (e instanceof ApiError && e.fieldErrors.code) setWarning(e.fieldErrors.detail ?? e.message)
      else toast(e.message, 'error')
    },
  })
  const term = q.trim().toLowerCase()
  const list = (options ?? []).filter((o) => !term || [o.name, o.email, o.affiliation, ...o.expertise].join(' ').toLowerCase().includes(term))

  return (
    <Dialog title="Assign reviewer" onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); if (pick) assign.mutate(!!warning) }}>
        {!pick ? (
          <>
            <input className="input" type="search" placeholder="Search name, institution, expertise" aria-label="Search reviewers" value={q} onChange={(e) => setQ(e.target.value)} />
            <div style={{ maxHeight: 340, overflowY: 'auto' }} role="listbox" aria-label="Reviewers">
              {isLoading && <Skeleton />}
              {list.map((o) => {
                const blocked = o.already_assigned || o.is_author
                return (
                  <button key={o.key} type="button" role="option" aria-selected={false} disabled={blocked} onClick={() => { setPick(o); setWarning('') }}
                    className="spread" style={{ all: 'unset', boxSizing: 'border-box', display: 'flex', justifyContent: 'space-between', gap: 12, width: '100%', padding: '10px 8px', borderTop: '1px solid var(--divider)', cursor: blocked ? 'not-allowed' : 'pointer', opacity: blocked ? 0.5 : 1 }}>
                    <span>
                      <strong>{o.name}</strong>{o.kind === 'guest' && <span className="small muted"> · guest</span>}
                      <span className="small muted" style={{ display: 'block' }}>{[o.affiliation, o.expertise.slice(0, 3).join(', ')].filter(Boolean).join(' · ') || o.email}</span>
                    </span>
                    <span className="small" style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                      {o.already_assigned ? 'Assigned' : o.is_author ? 'Author' : <>
                        <span className={`pill pill--${o.status === 'ok' ? 'green' : o.status === 'full' ? 'amber' : 'neutral'}`}>{o.status_label}</span>
                        <span className="muted" style={{ display: 'block' }}>{o.active}/{o.max_active} active{o.for_journal ? ` · ${s.journal.short_name}` : ''}</span></>}
                    </span>
                  </button>
                )
              })}
              {options && list.length === 0 && <p className="small muted">No match. Add people on the Reviewers screen.</p>}
            </div>
          </>
        ) : (
          <>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, padding: 12, border: '1px solid var(--border)', borderRadius: 10 }}>
              <span><strong>{pick.name}</strong><span className="small muted" style={{ display: 'block' }}>{pick.email}</span></span>
              <button type="button" className="btn btn--link btn--sm" onClick={() => setPick(null)}>Change</button>
            </div>
            <TextArea label="Note to the reviewer (optional)" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} hint="Included in their invitation email." />
            <label className="check"><input type="checkbox" checked={blinded} onChange={(e) => setBlinded(e.target.checked)} />Hide the author’s identity (blind review)</label>
            {warning && <div className="alert alert--error">{warning} Assign anyway?</div>}
          </>
        )}
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn btn--primary" disabled={!pick || assign.isPending}>{warning ? 'Assign anyway' : 'Assign and email'}</button>
        </div>
      </form>
    </Dialog>
  )
}

const DECISION_COPY: Record<Decision, { title: string; label: string; notes: string; required: boolean; btn: string; hint: string }> = {
  revise: { title: 'Request revisions', label: 'What should the author change?', notes: '', required: true, btn: 'Send to author', hint: 'Emailed to the author with a due date from Site settings.' },
  accept: { title: 'Accept manuscript', label: 'Internal note (optional)', notes: '', required: false, btn: 'Accept and notify', hint: 'The author is emailed that their manuscript is accepted.' },
  reject: { title: 'Reject manuscript', label: 'Note to the author (optional)', notes: '', required: false, btn: 'Reject and notify', hint: 'Included in the decision email. Reviews still in progress are withdrawn.' },
  new_round: { title: 'Send for another round', label: 'Internal note (optional)', notes: '', required: false, btn: 'Open new round', hint: 'Next, upload a review copy of the revised manuscript and assign reviewers.' },
}

function DecisionDialog({ s, decision, onDone, onClose }: { s: SubmissionDetailData; decision: Decision; onDone: (d: SubmissionDetailData) => void; onClose: () => void }) {
  const toast = useToast()
  const c = DECISION_COPY[decision]
  const [notes, setNotes] = useState('')
  const [err, setErr] = useState('')
  const go = useMutation({
    mutationFn: () => post<{ message: string; submission: SubmissionDetailData }>(`/submissions/${s.id}/decision/`, { decision, notes }),
    onSuccess: (r) => { onDone(r.submission); toast(r.message); onClose() },
    onError: (e) => setErr(e instanceof ApiError ? (e.fieldErrors.notes ?? e.message) : String(e)),
  })
  return (
    <Dialog title={c.title} onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); go.mutate() }}>
        <TextArea label={c.label} rows={5} required={c.required} value={notes} hint={c.hint} onChange={(e) => setNotes(e.target.value)} />
        {err && <div className="alert alert--error">{err}</div>}
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className={`btn ${decision === 'reject' ? 'btn--danger' : decision === 'accept' ? 'btn--success' : 'btn--primary'}`} disabled={go.isPending}>{c.btn}</button>
        </div>
      </form>
    </Dialog>
  )
}

function ProductionDialog({ s, onDone, onClose }: { s: SubmissionDetailData; onDone: (d: SubmissionDetailData) => void; onClose: () => void }) {
  const toast = useToast()
  const { data: issues, isLoading } = useQuery({ queryKey: ['draft-issues', s.id], queryFn: () => get<{ id: number; label: string; title: string; articles: number }[]>(`/submissions/${s.id}/draft-issues/`) })
  const [issue, setIssue] = useState<number | null>(null)
  const go = useMutation({
    mutationFn: () => post<{ message: string; submission: SubmissionDetailData; awaiting_payment?: boolean }>(`/submissions/${s.id}/production/`, { issue }),
    onSuccess: (r) => { onDone(r.submission); toast(r.message, r.awaiting_payment ? 'error' : 'ok'); onClose() },
    onError: (e) => toast(e.message, 'error'),
  })
  return (
    <Dialog title="Send to production" onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); go.mutate() }}>
        <p className="small" style={{ margin: 0 }}>This creates a draft article in the issue, with the title, author and (from Word files) abstract and keywords filled in. You then upload the typeset PDF in Volumes &amp; issues.</p>
        {isLoading && <Skeleton />}
        {issues?.length === 0 && <div className="alert alert--info">{s.journal.short_name} has no draft issue. <Link to={`/console/issues?journal=${s.journal.id}`}>Create one in Volumes &amp; issues</Link> first.</div>}
        <fieldset style={{ border: 0, margin: 0, padding: 0 }} className="stack">
          <legend className="sr-only">Issue</legend>
          {issues?.map((i) => (
            <label key={i.id} className="check"><input type="radio" name="issue" checked={issue === i.id} onChange={() => setIssue(i.id)} />
              <span>{i.label}{i.title && ` · ${i.title}`} <span className="small muted">· {i.articles} article{i.articles === 1 ? '' : 's'}</span></span></label>
          ))}
        </fieldset>
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn btn--primary" disabled={!issue || go.isPending}>Add to issue</button>
        </div>
      </form>
    </Dialog>
  )
}

function WaiveDialog({ id, name, onDone, onClose }: { id: number; name: string; onDone: (d: SubmissionDetailData) => void; onClose: () => void }) {
  const toast = useToast()
  const [reason, setReason] = useState('')
  const go = useMutation({
    mutationFn: () => post<SubmissionDetailData>(`/submissions/${id}/waive-fee/`, { reason }),
    onSuccess: (d) => { onDone(d); toast('Fee waived'); onClose() },
    onError: (e) => toast(e.message, 'error'),
  })
  return (
    <Dialog title={`Waive ${name} fee`} onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); go.mutate() }}>
        <TextArea label="Reason" required rows={3} value={reason} onChange={(e) => setReason(e.target.value)} hint="Kept in the manuscript’s record." />
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn btn--primary" disabled={!reason.trim() || go.isPending}>Waive fee</button>
        </div>
      </form>
    </Dialog>
  )
}

/* ------------------------------------------------------------- messages */

const THREAD_HINT: Record<MessageThread['kind'], string> = {
  author: 'Only the author and editors see this. Reviewers never do.',
  reviewer: 'Only this reviewer and editors see this. The author never does, and you appear as “Editorial office”.',
  office: 'Notes for the editorial team. Nobody outside it is told or can read them.',
}

function Messages({ id }: { id: number }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const { data: threads } = useQuery({
    queryKey: ['threads', id], queryFn: () => get<MessageThread[]>(`/submissions/${id}/threads/`),
  })
  const firstUnread = threads?.find((t) => t.unread > 0)?.key
  const key = params.get('thread') ?? firstUnread ?? 'author'
  const thread = threads?.find((t) => t.key === key) ?? threads?.[0]
  const pick = (k: string) => {
    const p = new URLSearchParams(params); p.set('thread', k); setParams(p, { replace: true })
  }

  const { data: msgs, isLoading } = useQuery({
    queryKey: ['thread', id, thread?.key], enabled: !!thread,
    queryFn: async () => {
      const rows = await get<ThreadMessage[]>(`/submissions/${id}/threads/${thread!.key}/`)
      qc.invalidateQueries({ queryKey: ['threads', id] })   // opening it marks it read
      qc.invalidateQueries({ queryKey: ['submissions'] })
      return rows
    },
  })

  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLOListElement>(null)
  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight }) }, [msgs])

  const send = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      fd.set('content', text)
      if (file) fd.set('attachment', file)
      return post<ThreadMessage[]>(`/submissions/${id}/threads/${thread!.key}/`, fd)
    },
    onSuccess: (rows) => {
      qc.setQueryData(['thread', id, thread!.key], rows)
      qc.invalidateQueries({ queryKey: ['threads', id] })
      setText(''); setFile(null); if (fileRef.current) fileRef.current.value = ''
      toast(thread!.kind === 'office' ? 'Note added' : 'Message sent; they’ve been emailed')
    },
    onError: (e) => toast(e instanceof ApiError ? Object.values(e.fieldErrors)[0] ?? e.message : String(e), 'error'),
  })
  const submit = (e: FormEvent) => { e.preventDefault(); if (text.trim() || file) send.mutate() }

  return (
    <section className="card stack" aria-label="Messages" id="messages">
      <h2 style={{ fontSize: 16 }}>Messages</h2>
      {!threads ? <Skeleton lines={3} /> : (
        <>
          <div role="tablist" aria-label="Conversations" className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
            {threads.map((t) => (
              <button key={t.key} type="button" role="tab" aria-selected={t.key === thread?.key}
                className={`btn btn--sm ${t.key === thread?.key ? 'btn--primary' : ''}`} onClick={() => pick(t.key)}>
                {t.label}
                {t.unread > 0 && <span className="pill pill--red" style={{ marginLeft: 6 }}>{t.unread}<span className="sr-only"> unread</span></span>}
              </button>
            ))}
          </div>
          {thread && <p className="small muted" style={{ margin: 0 }}>{THREAD_HINT[thread.kind]}</p>}

          <ol ref={listRef} className="stack" aria-live="polite"
            style={{ listStyle: 'none', margin: 0, padding: 0, gap: 8, maxHeight: 360, overflowY: 'auto' }}>
            {isLoading && <li><Skeleton lines={2} /></li>}
            {msgs?.length === 0 && <li className="small muted">No messages yet.</li>}
            {msgs?.map((m) => (
              <li key={m.id} style={{ display: 'flex', justifyContent: m.from_editor ? 'flex-end' : 'flex-start' }}>
                <div style={{
                  maxWidth: '80%', padding: '8px 12px', borderRadius: 12, fontSize: 14,
                  background: m.from_editor ? 'var(--ink)' : 'var(--surface-2, #f1f1ef)',
                  color: m.from_editor ? '#fff' : 'var(--ink)',
                }}>
                  <div style={{ fontWeight: 600, fontSize: 12, opacity: 0.85 }}>{m.sender}</div>
                  {m.content && <div style={{ whiteSpace: 'pre-wrap' }}>{m.content}</div>}
                  {m.attachment_url && <a href={m.attachment_url} target="_blank" rel="noreferrer"
                    style={{ color: 'inherit', fontSize: 13 }}>📎 {m.attachment_name}</a>}
                  <div style={{ fontSize: 11, opacity: 0.7 }}>{formatDate(m.created_at, true)}</div>
                </div>
              </li>
            ))}
          </ol>

          {thread && (
            <form className="stack" style={{ gap: 8 }} onSubmit={submit}>
              <TextArea label={thread.kind === 'office' ? 'Add a note' : 'Reply'} rows={3} value={text}
                onChange={(e) => setText(e.target.value)} />
              <div className="spread">
                <label className="small muted">Attach a file (max 10 MB){' '}
                  <input ref={fileRef} type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
                </label>
                <button type="submit" className="btn btn--primary" disabled={send.isPending || (!text.trim() && !file)}>
                  {thread.kind === 'office' ? 'Add note' : 'Send'}
                </button>
              </div>
            </form>
          )}
        </>
      )}
    </section>
  )
}
