import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ApiError, get } from '../../api/client'
import type { Journal, SubmissionListResponse } from '../../api/types'
import { ErrorNote, Skeleton, formatDate } from '../../components/ui'

export const SUB_PILL: Record<string, string> = {
  New: 'blue', 'Preparing for review': 'blue', 'In review': 'neutral', 'Reviews in': 'amber', 'With editor': 'amber',
  'Revisions requested': 'neutral', Revised: 'amber', Accepted: 'green', 'Awaiting payment': 'amber', 'Awaiting fee': 'amber',
  'In production': 'green', Published: 'green', Rejected: 'red',
}

const TABS = [
  { key: 'active', label: 'Active' }, { key: 'new', label: 'New' }, { key: 'review', label: 'In review' },
  { key: 'revisions', label: 'Revisions' }, { key: 'accepted', label: 'Accepted' },
  { key: 'published', label: 'Published' }, { key: 'rejected', label: 'Rejected' }, { key: 'all', label: 'All' },
]

export default function SubmissionsPage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') ?? 'active'
  const journal = params.get('journal') ?? 'all'
  const page = params.get('page') ?? '1'
  const [q, setQ] = useState(params.get('q') ?? '')
  useEffect(() => {
    const t = setTimeout(() => update({ q: q || null, page: null }), 300)
    return () => clearTimeout(t)
  }, [q]) // eslint-disable-line react-hooks/exhaustive-deps

  function update(next: Record<string, string | null>) {
    const p = new URLSearchParams(params)
    Object.entries(next).forEach(([k, v]) => (v === null ? p.delete(k) : p.set(k, v)))
    setParams(p, { replace: true })
  }

  const qs = new URLSearchParams({ tab, journal, page, q: params.get('q') ?? '' }).toString()
  const { data, isLoading, error } = useQuery({
    queryKey: ['submissions', qs], queryFn: () => get<SubmissionListResponse>(`/submissions/?${qs}`), placeholderData: keepPreviousData,
  })
  const { data: journals } = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })

  if (error instanceof ApiError && error.status === 403) {
    return <div className="card">Only the Editor-in-Chief and Associate editors handle submissions.</div>
  }

  return (
    <>
      <div className="page-head">
        <div><h1>Submissions</h1><p>Manuscripts from desk check to decision. Accepted work goes on to an issue.</p></div>
      </div>

      <div role="tablist" aria-label="Submission stages" className="row" style={{ gap: 20, borderBottom: '1px solid var(--border)', flexWrap: 'wrap' }}>
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key}
            onClick={() => update({ tab: t.key === 'active' ? null : t.key, page: null })}
            style={{
              font: 'inherit', fontWeight: 600, padding: '10px 2px', border: 0, background: 'transparent', cursor: 'pointer',
              borderBottom: `3px solid ${tab === t.key ? 'var(--ink)' : 'transparent'}`, marginBottom: -1,
              color: tab === t.key ? 'var(--ink)' : 'var(--ink-2)',
            }}>
            {t.label} <span className="pill pill--neutral" style={{ marginLeft: 4 }}>{data?.counts[t.key] ?? '…'}</span>
          </button>
        ))}
      </div>

      <div className="row" style={{ gap: 12 }}>
        <label style={{ flex: '1 1 280px' }}>
          <span className="sr-only">Search submissions</span>
          <input className="input" type="search" placeholder="Search title, manuscript ID or author" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        {journals && journals.length > 1 && (
          <label className="row" style={{ fontSize: 14, color: 'var(--ink-2)', gap: 8 }}>Journal
            <select className="select" style={{ width: 'auto' }} value={journal} onChange={(e) => update({ journal: e.target.value === 'all' ? null : e.target.value, page: null })}>
              <option value="all">All journals</option>
              {journals.map((j) => <option key={j.id} value={j.id}>{j.short_name}</option>)}
            </select>
          </label>
        )}
      </div>
      <ErrorNote error={error} />

      <div className="card card--flush">
        <div className="table-wrap">
          <table className="table" style={{ minWidth: 760 }}>
            <thead>
              <tr><th scope="col">Manuscript</th><th scope="col">Journal</th><th scope="col">Author</th>
                <th scope="col">Reviews</th><th scope="col">Status</th><th scope="col">Updated</th></tr>
            </thead>
            <tbody>
              {isLoading && <tr><td colSpan={6}><Skeleton /></td></tr>}
              {data?.results.map((s) => (
                <tr key={s.id}>
                  <td>
                    <Link to={`/console/submissions/${s.id}`} style={{ fontWeight: 600, color: 'var(--ink)' }}>{s.title}</Link>
                    <div className="small muted mono">{s.manuscript_id} · submitted {formatDate(s.submitted_at)}</div>
                    {s.unread_messages > 0 && <span className="pill pill--blue" style={{ marginTop: 4 }}>{s.unread_messages} new message{s.unread_messages > 1 ? 's' : ''}</span>}
                  </td>
                  <td style={{ color: s.journal.color, fontWeight: 600 }}>{s.journal.short_name}</td>
                  <td>{s.author}</td>
                  <td style={{ whiteSpace: 'nowrap' }}>
                    {s.reviews.total ? <>{s.reviews.done} / {s.reviews.total}</> : <span className="muted">—</span>}
                    {s.reviews.overdue > 0 && <span className="pill pill--red" style={{ marginLeft: 6 }}>{s.reviews.overdue} overdue</span>}
                  </td>
                  <td><span className={`pill pill--${SUB_PILL[s.status_label] ?? 'neutral'}`}>{s.status_label}</span></td>
                  <td className="small muted" style={{ whiteSpace: 'nowrap' }}>{formatDate(s.updated_at)}</td>
                </tr>
              ))}
              {data?.results.length === 0 && <tr><td colSpan={6} className="empty">Nothing here.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
      {data && data.pages > 1 && (
        <nav className="row" aria-label="Pages" style={{ justifyContent: 'center' }}>
          <button type="button" className="btn btn--sm" disabled={data.page <= 1} onClick={() => update({ page: String(data.page - 1) })}>Previous</button>
          <span className="small muted">Page {data.page} of {data.pages}</span>
          <button type="button" className="btn btn--sm" disabled={data.page >= data.pages} onClick={() => update({ page: String(data.page + 1) })}>Next</button>
        </nav>
      )}
    </>
  )
}
