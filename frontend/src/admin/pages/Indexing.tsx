import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, api, get } from '../../api/client'
import type { SiteSettingsResponse } from '../../api/types'
import { Input, Skeleton, useToast } from '../../components/ui'
import { ImageField } from './Settings'

type Service = { id: number; journal: number | null; name: string; url: string; logo: string | null; is_active: boolean }

/** Indexes and memberships on the public site. Saves on its own, like the homepage slides. */
type Journals = SiteSettingsResponse['journals']

export default function Indexing({ journals }: { journals: Journals }) {
  const qc = useQueryClient()
  const toast = useToast()
  const { data } = useQuery({ queryKey: ['indexing'], queryFn: () => get<Service[]>('/indexing/') })
  const [editing, setEditing] = useState<Service | 'new' | null>(null)
  const setRows = (r: Service[]) => qc.setQueryData(['indexing'], r)
  const remove = useMutation({
    mutationFn: (id: number) => api<Service[]>(`/indexing/${id}/`, { method: 'DELETE' }),
    onSuccess: (r) => { setRows(r); toast('Removed') }, onError: (e) => toast(e.message, 'error'),
  })
  const where = (id: number | null) => (id ? journals.find((j) => j.id === id)?.short_name ?? 'One journal' : 'All journals')
  return (
    <section className="card stack" aria-label="Indexing and memberships">
      <div className="spread"><h2 style={{ fontSize: 17 }}>Indexing and memberships</h2>
        <button type="button" className="btn btn--sm btn--primary" onClick={() => setEditing('new')}>Add</button></div>
      <p className="small muted" style={{ margin: 0 }}>Shown on the home page and journal pages. Only list services that have actually accepted the journal; readers and accreditors check.</p>
      {!data ? <Skeleton /> : data.length === 0 && !editing ? <div className="empty">None yet, so nothing is shown to readers.</div> : data.map((s) => (
        <div key={s.id} className="spread" style={{ borderTop: '1px solid var(--border)', paddingTop: 10, opacity: s.is_active ? 1 : 0.6 }}>
          <div className="row" style={{ gap: 12 }}>
            {s.logo && <img src={s.logo} alt="" style={{ width: 72, height: 36, objectFit: 'contain' }} />}
            <div><strong>{s.name}</strong><div className="small muted">{where(s.journal)}{!s.is_active && ' · Hidden'}</div></div>
          </div>
          <div className="row" style={{ gap: 4 }}>
            <button type="button" className="btn btn--sm" onClick={() => setEditing(s)}>Edit</button>
            <button type="button" className="btn btn--sm btn--danger" onClick={() => { if (window.confirm(`Remove “${s.name}”?`)) remove.mutate(s.id) }}>Remove</button>
          </div>
        </div>
      ))}
      {editing && <ServiceForm key={editing === 'new' ? 'new' : editing.id} s={editing === 'new' ? null : editing} journals={journals}
        onDone={(r) => { setRows(r); setEditing(null) }} onCancel={() => setEditing(null)} />}
    </section>
  )
}

function ServiceForm({ s, journals, onDone, onCancel }: { s: Service | null; journals: Journals; onDone: (r: Service[]) => void; onCancel: () => void }) {
  const toast = useToast()
  const [d, setD] = useState({ name: s?.name ?? '', url: s?.url ?? '', journal: s?.journal ? String(s.journal) : '', is_active: s?.is_active ?? true })
  const [file, setFile] = useState<File | null | undefined>(undefined)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      Object.entries(d).forEach(([k, v]) => fd.set(k, String(v)))
      if (file) fd.set('logo', file)
      return api<Service[]>(s ? `/indexing/${s.id}/` : '/indexing/', { method: s ? 'PATCH' : 'POST', body: fd })
    },
    onSuccess: (r) => { toast('Saved'); onDone(r) },
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors); else toast(e.message, 'error') },
  })
  return (
    <div className="stack" style={{ borderTop: '1px solid var(--border)', paddingTop: 14 }} onKeyDown={(e) => { if (e.key === 'Enter' && (e.target as HTMLElement).tagName === 'INPUT') e.preventDefault() }}>
      <div className="grid-2">
        <Input label="Name" value={d.name} error={errors.name} maxLength={120} onChange={(e) => setD({ ...d, name: e.target.value })} />
        <Input label="Link (optional)" type="url" value={d.url} error={errors.url} placeholder="https://" onChange={(e) => setD({ ...d, url: e.target.value })} />
      </div>
      <label className="field"><span>Applies to</span>
        <select className="select" value={d.journal} onChange={(e) => setD({ ...d, journal: e.target.value })}>
          <option value="">All journals</option>
          {journals.map((j) => <option key={j.id} value={j.id}>{j.name}</option>)}
        </select></label>
      <ImageField label="Logo (optional)" current={s?.logo ?? null} file={file} onPick={(f) => setFile(f === null ? undefined : f)} hint="PNG or JPEG, up to 2 MB. Without one, the name is shown." />
      {errors.logo && <span className="field__error">{errors.logo}</span>}
      <label className="check"><input type="checkbox" checked={d.is_active} onChange={(e) => setD({ ...d, is_active: e.target.checked })} /> Shown on the public site</label>
      <div className="row">
        <button type="button" className="btn btn--primary" disabled={m.isPending || !d.name.trim()} onClick={() => m.mutate()}>Save</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  )
}
