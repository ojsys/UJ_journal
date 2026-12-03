import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, get } from '../../api/client'
import type { Article, ArticleListResponse, ArticleRow, Journal } from '../../api/types'
import { ErrorNote, Skeleton, StatusPill, formatDate } from '../../components/ui'
import { ArticleForm } from './Issues'

const TABS = [
  { key: 'all', label: 'All' }, { key: 'published', label: 'Published' }, { key: 'ready', label: 'Ready' },
  { key: 'missing_pdf', label: 'Missing PDF' }, { key: 'draft', label: 'Draft' }, { key: 'no_issue', label: 'Not in an issue' },
]

export default function ArticlesPage() {
  const [params, setParams] = useSearchParams()
  const status = params.get('status') ?? 'all'
  const journal = params.get('journal') ?? 'all'
  const page = params.get('page') ?? '1'
  const editing = params.get('edit')
  const [q, setQ] = useState(params.get('q') ?? '')

  function update(next: Record<string, string | null>) {
    const p = new URLSearchParams(params)
    Object.entries(next).forEach(([k, v]) => (v === null ? p.delete(k) : p.set(k, v)))
    setParams(p, { replace: true })
  }
  useEffect(() => {
    const t = setTimeout(() => { if ((params.get('q') ?? '') !== q) update({ q: q || null, page: null }) }, 300)
    return () => clearTimeout(t)
  }, [q]) // eslint-disable-line react-hooks/exhaustive-deps

  const qs = new URLSearchParams({ status, journal, page, q: params.get('q') ?? '' }).toString()
  const { data, isLoading, error } = useQuery({
    queryKey: ['articles', qs], queryFn: () => get<ArticleListResponse>(`/articles/?${qs}`), placeholderData: keepPreviousData,
  })
  const { data: journals } = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })

  if (error instanceof ApiError && error.status === 403) {
    return <div className="card">Only the Editor-in-Chief and Managing editors manage published articles.</div>
  }

  return (
    <>
      <div className="page-head">
        <div><h1>Articles</h1><p>Every article across your journals. New articles are added inside an issue.</p></div>
        <div className="row">
          <a className="btn" href="/api/v1/export/articles.csv" download>Export CSV</a>
          <Link className="btn btn--primary" to="/console/issues">Go to issues</Link>
        </div>
      </div>

      <div role="tablist" aria-label="Article status" className="row" style={{ gap: 20, borderBottom: '1px solid var(--border)', flexWrap: 'wrap' }}>
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={status === t.key}
            onClick={() => update({ status: t.key === 'all' ? null : t.key, page: null })}
            style={{
              font: 'inherit', fontWeight: 600, padding: '10px 2px', border: 0, background: 'transparent', cursor: 'pointer',
              borderBottom: `3px solid ${status === t.key ? 'var(--ink)' : 'transparent'}`, marginBottom: -1,
              color: status === t.key ? 'var(--ink)' : 'var(--ink-2)',
            }}>
            {t.label} <span className="pill pill--neutral" style={{ marginLeft: 4 }}>{data?.counts[t.key] ?? '…'}</span>
          </button>
        ))}
      </div>

      <div className="row" style={{ gap: 12 }}>
        <label style={{ flex: '1 1 280px' }}>
          <span className="sr-only">Search articles</span>
          <input className="input" type="search" placeholder="Search title, author, keyword or DOI" value={q} onChange={(e) => setQ(e.target.value)} />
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

      <div className="columns">
        <div className="col-main" style={{ gap: 12 }}>
          <div className="card card--flush">
            <div className="table-wrap">
              <table className="table" style={{ minWidth: editing ? 0 : 820 }}>
                <thead>
                  <tr>
                    <th scope="col">Article</th><th scope="col">Journal &amp; issue</th>
                    {!editing && <><th scope="col">Pages</th><th scope="col">Views</th><th scope="col">Downloads</th></>}
                    <th scope="col">Status</th><th scope="col"><span className="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading && <tr><td colSpan={7}><Skeleton /></td></tr>}
                  {data?.results.map((a) => <Row key={a.id} a={a} compact={!!editing} selected={editing === String(a.id)}
                    onEdit={() => update({ edit: String(a.id) })} />)}
                  {data?.results.length === 0 && <tr><td colSpan={7} className="empty">No articles match.</td></tr>}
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
        </div>
        {editing && <EditPanel key={editing} id={editing} row={data?.results.find((r) => String(r.id) === editing)} onClose={() => update({ edit: null })} />}
      </div>
    </>
  )
}

function Row({ a, compact, selected, onEdit }: { a: ArticleRow; compact: boolean; selected: boolean; onEdit: () => void }) {
  return (
    <tr className={selected ? 'is-selected' : ''}>
      <td>
        <div style={{ fontWeight: 600 }}>{a.title}</div>
        <div className="small muted">{a.authors.join(', ')}{a.published_at && ` · ${formatDate(a.published_at)}`}</div>
      </td>
      <td style={{ whiteSpace: 'nowrap' }}>
        {a.journal && <span style={{ color: a.journal.color, fontWeight: 600 }}>{a.journal.short_name}</span>}
        <div className="small muted">{a.issue
          ? <Link to={`/console/issues?journal=${a.journal?.id}&issue=${a.issue.id}`}>{a.issue.label}</Link>
          : 'Not in an issue'}</div>
      </td>
      {!compact && <>
        <td>{a.pages || '—'}</td>
        <td>{a.views.toLocaleString()}</td>
        <td>{a.downloads.toLocaleString()}</td>
      </>}
      <td><StatusPill status={a.display_status} /></td>
      <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
        {a.display_status === 'Published' && <a className="btn btn--link btn--sm" href={`/articles/${a.id}/`} target="_blank" rel="noreferrer">View<span className="sr-only"> {a.title} on the public site</span></a>}
        <button type="button" className="btn btn--link btn--sm" onClick={onEdit}>Edit<span className="sr-only"> {a.title}</span></button>
      </td>
    </tr>
  )
}

function EditPanel({ id, row, onClose }: { id: string; row?: ArticleRow; onClose: () => void }) {
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['article', id], queryFn: () => get<Article>(`/articles/${id}/`) })
  if (isLoading) return <div className="card col-side"><Skeleton lines={6} /></div>
  if (error || !data) return <div className="col-side"><ErrorNote error={error} /></div>
  return (
    <div className="col-side" style={{ flex: '3 1 480px' }}>
      <ArticleForm
        issue={data.issue ? { id: data.issue } : null}
        issueTitle={row?.issue?.label ?? ''}
        journalId={row?.journal?.id}
        article={data}
        onClose={onClose}
        onSaved={() => {
          qc.invalidateQueries({ queryKey: ['articles'] })
          qc.invalidateQueries({ queryKey: ['article', id] })
          qc.invalidateQueries({ queryKey: ['issue'] })
          onClose()
        }}
      />
    </div>
  )
}
