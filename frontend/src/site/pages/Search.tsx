import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ErrorNote, Skeleton } from '../../components/ui'
import { pub, useSite, useTitle } from '../hooks'
import { ArticleItem } from '../parts'
import type { SearchData } from '../types'

const FIELDS = [['title', 'Title'], ['authors', 'Authors'], ['keywords', 'Keywords'], ['abstract', 'Abstract']] as const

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
  const fields = params.get('in')?.split(',').filter(Boolean) ?? []
  const toggleField = (f: string) => set({ in: (fields.includes(f) ? fields.filter((x) => x !== f) : [...fields, f]).join(',') || null })
  const filtered = ['q', 'in', 'journal', 'volume', 'keyword', 'year'].some((k) => params.get(k))
  const qs = new URLSearchParams(['q', 'in', 'journal', 'volume', 'keyword', 'year', 'sort', 'page'].flatMap((k) => (params.get(k) ? [[k, params.get(k)!]] : []))).toString()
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
      <fieldset className="row small" style={{ gap: 14, border: 0, margin: 0, padding: 0 }}>
        <legend className="sr-only">Search in</legend>
        <span className="muted" aria-hidden>Search in</span>
        {FIELDS.map(([k, label]) => <label key={k} className="row" style={{ gap: 6 }}><input type="checkbox" checked={fields.includes(k)} onChange={() => toggleField(k)} />{label}</label>)}
        <span className="muted">{fields.length === 0 && 'Everything, unless you tick one'}</span>
      </fieldset>
      <div className="row" style={{ gap: 12 }}>
        <label className="row small" style={{ gap: 6 }}>Journal
          <select className="select" style={{ width: 'auto' }} value={params.get('journal') ?? ''} onChange={(e) => set({ journal: e.target.value, volume: null })}>
            <option value="">All journals</option>
            {site?.journals.map((j) => <option key={j.slug} value={j.slug}>{j.short_name}</option>)}
          </select></label>
        {params.get('journal') && (data?.volumes.length ?? 0) > 0 && (
          <label className="row small" style={{ gap: 6 }}>Volume
            <select className="select" style={{ width: 'auto' }} value={params.get('volume') ?? ''} onChange={(e) => set({ volume: e.target.value })}>
              <option value="">All volumes</option>
              {data!.volumes.map((v) => <option key={v} value={v}>Vol. {v}</option>)}
            </select></label>
        )}
        <label className="row small" style={{ gap: 6 }}>Year
          <select className="select" style={{ width: 'auto' }} value={params.get('year') ?? ''} onChange={(e) => set({ year: e.target.value })}>
            <option value="">Any year</option>
            {data?.years.map((y) => <option key={y} value={y}>{y}</option>)}
          </select></label>
        <label className="row small" style={{ gap: 6 }}>Sort
          <select className="select" style={{ width: 'auto' }} value={params.get('sort') ?? 'newest'} onChange={(e) => set({ sort: e.target.value === 'newest' ? null : e.target.value })}>
            <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="views">Most read</option><option value="title">Title A–Z</option>
          </select></label>
        {data && <span className="small muted" role="status" style={{ marginLeft: 'auto' }}>{data.total} article{data.total === 1 ? '' : 's'}</span>}
      </div>
      {data && (data.keywords.length > 0 || filtered) && (
        <div className="row" style={{ gap: 8 }}>
          {params.get('keyword')
            ? <button type="button" className="kw is-on" onClick={() => set({ keyword: null })}>{params.get('keyword')} <span aria-hidden>×</span><span className="sr-only">, remove keyword</span></button>
            : data.keywords.map((k) => <button type="button" key={k.name} className="kw" onClick={() => set({ keyword: k.name })}>{k.name} <span className="muted">{k.count}</span></button>)}
          {filtered && <button type="button" className="btn btn--link btn--sm" onClick={() => setParams({})}>Clear all</button>}
        </div>
      )}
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
