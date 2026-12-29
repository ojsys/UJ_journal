import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, api, get, post } from '../../api/client'
import type { SitePageRow } from '../../api/types'
import RichText from '../../components/RichText'
import { ErrorNote, Input, Skeleton, formatDate, useToast } from '../../components/ui'

const KEY = ['site-pages']

export default function SitePagesPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const { data, isLoading, error } = useQuery({ queryKey: KEY, queryFn: () => get<SitePageRow[]>('/site-pages/') })
  const [editing, setEditing] = useState<SitePageRow | 'new' | null>(null)
  const refresh = () => qc.invalidateQueries({ queryKey: KEY })
  const remove = useMutation({
    mutationFn: (id: number) => api(`/site-pages/${id}/`, { method: 'DELETE' }),
    onSuccess: () => { refresh(); setEditing(null); toast('Page deleted') }, onError: (e) => toast(e.message, 'error'),
  })
  if (error instanceof ApiError && error.status === 403) return <div className="card">Only super admins can edit site pages.</div>
  return (
    <>
      <div className="page-head">
        <div><h1>Site pages</h1><p>About us, Privacy and other pages about the whole site. Each journal’s own pages are under Journals.</p></div>
        <button type="button" className="btn btn--primary" onClick={() => setEditing('new')}>Add page</button>
      </div>
      <ErrorNote error={error} />
      <section className="card stack" aria-label="Pages">
        {isLoading && <Skeleton lines={3} />}
        {data?.map((p, i) => (
          <div key={p.id} className="spread" style={i ? { borderTop: '1px solid var(--border)', paddingTop: 12 } : undefined}>
            <div><strong>{p.title}</strong>{' '}
              <span className={`pill pill--${p.is_published ? 'green' : 'amber'}`}>{p.is_published ? 'Published' : 'Not published'}</span>
              <div className="small muted">{p.is_published ? <a href={p.path} target="_blank" rel="noreferrer">{p.path}</a> : p.path} · updated {formatDate(p.updated_at)}{p.is_published && !p.show_in_footer && ' · not in the footer'}</div></div>
            <div className="row">
              <button type="button" className="btn btn--sm" onClick={() => setEditing(p)}>Edit</button>
              {!p.built_in && <button type="button" className="btn btn--sm btn--danger" disabled={remove.isPending}
                onClick={() => { if (window.confirm(`Delete “${p.title}”? This can’t be undone.`)) remove.mutate(p.id) }}>Delete</button>}
            </div>
          </div>
        ))}
      </section>
      {editing && <PageForm key={editing === 'new' ? 'new' : editing.id} page={editing === 'new' ? null : editing}
        onCancel={() => setEditing(null)} onDone={() => { refresh(); setEditing(null) }} />}
    </>
  )
}

function PageForm({ page, onDone, onCancel }: { page: SitePageRow | null; onDone: () => void; onCancel: () => void }) {
  const toast = useToast()
  const [d, setD] = useState({ title: page?.title ?? '', content: page?.content ?? '', is_published: page?.is_published ?? true, show_in_footer: page?.show_in_footer ?? true })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const m = useMutation({
    mutationFn: () => page ? api<SitePageRow>(`/site-pages/${page.id}/`, { method: 'PATCH', body: d }) : post<SitePageRow>('/site-pages/', d),
    onSuccess: () => { toast('Page saved'); onDone() },
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors); else toast(e.message, 'error') },
  })
  return (
    <form className="card stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
      <h2 style={{ fontSize: 17 }}>{page ? `Edit “${page.title}”` : 'New page'}</h2>
      {page?.slug === 'privacy' && !page.is_published && <div className="alert alert--info">This is a starting draft. Have the University read and approve it before you publish it. Google asks for a privacy page address when you set up Google sign-in.</div>}
      <Input label="Title" required value={d.title} error={errors.title} onChange={(e) => setD({ ...d, title: e.target.value })} />
      <RichText label="Content" toolbar="full" value={d.content} error={errors.content} minHeight={320} onChange={(content) => setD((x) => ({ ...x, content }))}
        hint={page?.slug === 'about' ? 'The list of journals is added below this automatically.' : undefined} />
      <label className="check"><input type="checkbox" checked={d.is_published} onChange={(e) => setD({ ...d, is_published: e.target.checked })} /> Published</label>
      <label className="check"><input type="checkbox" checked={d.show_in_footer} onChange={(e) => setD({ ...d, show_in_footer: e.target.checked })} /> Link to it in the footer</label>
      <div className="row"><button type="submit" className="btn btn--primary" disabled={m.isPending || !d.title.trim()}>Save page</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button></div>
    </form>
  )
}
