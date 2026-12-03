import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ErrorNote, Skeleton } from '../../components/ui'
import { pub, useSite, useTitle } from '../hooks'
import { ArticleItem } from '../parts'
import type { SearchData } from '../types'

export default function SearchPage() {
  useTitle('Search articles')
  const { data: site } = useSite()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState(params.get('q') ?? '')
  useEffect(() => { setQ(params.get('q') ?? '') }, [params])
  const set = (next: Record<string, string | null>) => {
    const p = new URLSearchParams(params)
    Object.entries(next).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k)))
    if (!('page' in next)) p.delete('page')
    setParams(p)
  }
  const qs = new URLSearchParams(['q', 'journal', 'year', 'sort', 'page'].flatMap((k) => (params.get(k) ? [[k, params.get(k)!]] : []))).toString()
  const { data, isLoading, error } = useQuery({
    queryKey: ['public', 'search', qs], queryFn: () => pub<SearchData>(`search/?${qs}`), placeholderData: keepPreviousData,
  })

  return (
    <div className="wrap section stack" style={{ gap: 20 }}>
      <h1>Search articles</h1>
      <form role="search" className="row" style={{ gap: 8 }} onSubmit={(e) => { e.preventDefault(); set({ q: q.trim() || null }) }}>
        <label style={{ flex: '1 1 320px' }}><span className="sr-only">Search</span>
          <input className="input" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Title, author, keyword or DOI" /></label>
        <button className="btn btn--primary" type="submit">Search</button>
      </form>
      <div className="row" style={{ gap: 12 }}>
        <label className="row small" style={{ gap: 6 }}>Journal
          <select className="select" style={{ width: 'auto' }} value={params.get('journal') ?? ''} onChange={(e) => set({ journal: e.target.value })}>
            <option value="">All journals</option>
            {site?.journals.map((j) => <option key={j.slug} value={j.slug}>{j.short_name}</option>)}
          </select></label>
        <label className="row small" style={{ gap: 6 }}>Year
          <select className="select" style={{ width: 'auto' }} value={params.get('year') ?? ''} onChange={(e) => set({ year: e.target.value })}>
            <option value="">Any year</option>
            {data?.years.map((y) => <option key={y} value={y}>{y}</option>)}
          </select></label>
        <label className="row small" style={{ gap: 6 }}>Sort
          <select className="select" style={{ width: 'auto' }} value={params.get('sort') ?? 'newest'} onChange={(e) => set({ sort: e.target.value === 'newest' ? null : e.target.value })}>
            <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="title">Title A–Z</option>
          </select></label>
        {data && <span className="small muted" role="status" style={{ marginLeft: 'auto' }}>{data.total} article{data.total === 1 ? '' : 's'}</span>}
      </div>
      <ErrorNote error={error} />
      <div className="card">
        {isLoading ? <Skeleton lines={6} /> : (
          <div className="alist">
            {data?.results.map((a) => <ArticleItem key={a.id} a={a} />)}
            {data?.results.length === 0 && <p className="muted">No articles match. Try fewer words or another journal.</p>}
          </div>
        )}
      </div>
      {data && data.pages > 1 && (
        <nav className="row" aria-label="Pages" style={{ justifyContent: 'center' }}>
          <button type="button" className="btn btn--sm" disabled={data.page <= 1} onClick={() => set({ page: String(data.page - 1) })}>Previous</button>
          <span className="small muted">Page {data.page} of {data.pages}</span>
          <button type="button" className="btn btn--sm" disabled={data.page >= data.pages} onClick={() => set({ page: String(data.page + 1) })}>Next</button>
        </nav>
      )}
    </div>
  )
}
