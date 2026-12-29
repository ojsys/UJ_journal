import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { get } from '../../api/client'
import { ErrorNote, Skeleton, formatDate } from '../../components/ui'
import { useSite, useTitle } from '../hooks'
import type { AuthorRow, ReviewRow } from './types'

const PILL: Record<string, string> = {
  Received: 'blue', 'Under review': 'neutral', 'Revisions requested': 'amber', 'Revised, with the editors': 'neutral',
  Accepted: 'green', 'Accepted, fee due': 'amber', 'Processing fee due': 'amber', 'Proof to check': 'amber', Published: 'green', 'Not accepted': 'red',
}
export const pillFor = (label: string) => `pill pill--${PILL[label] ?? 'neutral'}`

export const useMySubmissions = () => useQuery({ queryKey: ['me', 'submissions'], queryFn: () => get<AuthorRow[]>('/account/submissions/') })
export const useMyReviews = () => useQuery({ queryKey: ['me', 'reviews'], queryFn: () => get<ReviewRow[]>('/account/reviews/') })

export default function DashboardPage() {
  useTitle('My dashboard')
  const { data: site } = useSite()
  const subs = useMySubmissions()
  const revs = useMyReviews()
  const activeReviews = revs.data?.filter((r) => r.status === 'active') ?? []
  const todo = [
    ...(subs.data?.filter((s) => s.needs_action || s.unread_messages) ?? []).map((s) => ({
      key: `s${s.id}`, to: `/submissions/${s.id}`,
      text: s.proof_waiting ? `Check the proof of ${s.manuscript_id}` : s.status === 'revision_requested' ? `Upload your revised manuscript for ${s.manuscript_id}`
        : s.fee_due === 'processing' ? `Pay the processing fee for ${s.manuscript_id}` : s.unread_messages ? `New message from the editors about ${s.manuscript_id}` : `Pay the ${s.fee_due ?? 'publication'} fee for ${s.manuscript_id}`,
    })),
    ...activeReviews.map((r) => ({ key: `r${r.id}`, to: r.url, text: `Review ${r.manuscript_id}, due ${formatDate(r.due)}${r.overdue ? ' (overdue)' : ''}` })),
    ...(revs.data?.filter((r) => r.status !== 'active' && r.unread_messages) ?? []).map((r) => ({
      key: `m${r.id}`, to: `${r.url}#messages`, text: `New message from the editors about ${r.manuscript_id}` })),
  ]
  return (
    <div className="wrap section stack" style={{ gap: 28 }}>
      <div className="spread">
        <div><h1>Hello{site?.user ? `, ${site.user.name.split(' ')[0]}` : ''}</h1>
          <p className="muted" style={{ marginTop: 4 }}>Your manuscripts and reviews.</p></div>
        <div className="row">
          <Link className="btn" to="/profile/">My profile</Link>
          <Link className="btn btn--primary" to="/submissions/new/">Submit a manuscript</Link>
        </div>
      </div>

      {todo.length > 0 && (
        <section className="notice stack" style={{ gap: 8 }} aria-label="Needs your attention">
          <strong>Needs your attention</strong>
          <ul style={{ margin: 0, paddingLeft: 18 }}>{todo.map((t) => <li key={t.key}><Link to={t.to}>{t.text}</Link></li>)}</ul>
        </section>
      )}

      <section className="stack" style={{ gap: 12 }}>
        <h2 style={{ fontSize: 20 }}>My submissions</h2>
        <ErrorNote error={subs.error} />
        <SubmissionTable rows={subs.data} loading={subs.isLoading} />
      </section>

      {(revs.data?.length ?? 0) > 0 && (
        <section className="stack" style={{ gap: 12 }}>
          <h2 style={{ fontSize: 20 }}>My reviews</h2>
          <ReviewTable rows={revs.data!} />
        </section>
      )}

      {site?.accept_reviewer_applications && !revs.data?.length && (
        <p className="small muted">Have expertise to share? <Link to="/reviewers/apply/">Volunteer as a peer reviewer</Link>.</p>
      )}
    </div>
  )
}

export function SubmissionTable({ rows, loading }: { rows?: AuthorRow[]; loading: boolean }) {
  if (loading) return <div className="card"><Skeleton lines={3} /></div>
  if (!rows?.length) {
    return <div className="card empty stack" style={{ alignItems: 'center', gap: 10 }}>
      <span>You haven’t submitted anything yet.</span>
      <Link className="btn btn--primary btn--sm" to="/submissions/new/">Submit your first manuscript</Link>
    </div>
  }
  return (
    <div className="card card--flush"><div className="table-wrap">
      <table className="table" style={{ minWidth: 640 }}>
        <thead><tr><th scope="col">Manuscript</th><th scope="col">Journal</th><th scope="col">Status</th><th scope="col">Submitted</th></tr></thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.id}>
              <td><Link to={`/submissions/${s.id}`} style={{ fontWeight: 600, color: 'var(--ink)' }}>{s.title}</Link>
                <div className="small muted mono">{s.manuscript_id}</div>
                {s.unread_messages > 0 && <span className="pill pill--blue">{s.unread_messages} new message{s.unread_messages > 1 ? 's' : ''}</span>}</td>
              <td style={{ color: s.journal.color, fontWeight: 600 }}>{s.journal.short_name}</td>
              <td><span className={pillFor(s.status_label)}>{s.status_label}</span></td>
              <td className="small muted">{formatDate(s.submitted_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div></div>
  )
}

export function ReviewTable({ rows }: { rows: ReviewRow[] }) {
  return (
    <div className="card card--flush"><div className="table-wrap">
      <table className="table" style={{ minWidth: 640 }}>
        <thead><tr><th scope="col">Manuscript</th><th scope="col">Journal</th><th scope="col">Status</th><th scope="col">Due</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td><Link to={r.url} style={{ fontWeight: 600, color: 'var(--ink)' }}>{r.title}</Link><div className="small muted mono">{r.manuscript_id}</div></td>
              <td style={{ color: r.journal.color, fontWeight: 600 }}>{r.journal.short_name}</td>
              <td>{r.status === 'active'
                ? <span className={`pill pill--${r.overdue ? 'red' : 'amber'}`}>{r.overdue ? 'Overdue' : 'To review'}</span>
                : <span className="pill pill--green">Submitted</span>}
                {r.unread_messages > 0 && <span className="pill pill--blue" style={{ marginLeft: 6 }}>{r.unread_messages} new message{r.unread_messages > 1 ? 's' : ''}</span>}</td>
              <td className="small muted">{r.status === 'active' ? formatDate(r.due) : `Sent ${formatDate(r.completed_at)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div></div>
  )
}

export function MySubmissionsPage() {
  useTitle('My submissions')
  const subs = useMySubmissions()
  return (
    <div className="wrap section stack">
      <div className="spread"><h1>My submissions</h1><Link className="btn btn--primary" to="/submissions/new/">Submit a manuscript</Link></div>
      <ErrorNote error={subs.error} />
      <SubmissionTable rows={subs.data} loading={subs.isLoading} />
    </div>
  )
}

export function MyReviewsPage() {
  useTitle('My reviews')
  const revs = useMyReviews()
  return (
    <div className="wrap section stack">
      <h1>My reviews</h1>
      <ErrorNote error={revs.error} />
      {revs.isLoading ? <div className="card"><Skeleton /></div>
        : revs.data?.length ? <ReviewTable rows={revs.data} /> : <div className="card empty">You have no review assignments.</div>}
    </div>
  )
}
