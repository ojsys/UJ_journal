import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, api, get, post } from '../../api/client'
import { Input, Skeleton, useToast } from '../../components/ui'
import { ImageField } from './Settings'

type Slide = { id: number; title: string; subtitle: string; image: string | null; button_text: string; button_url: string; order: number; is_active: boolean }
const EMPTY = { title: '', subtitle: '', button_text: '', button_url: '', is_active: true }

/** Homepage hero slides. Lives inside the settings form, so it saves with its own buttons. */
export default function HeroSlides() {
  const qc = useQueryClient()
  const toast = useToast()
  const { data } = useQuery({ queryKey: ['hero-slides'], queryFn: () => get<Slide[]>('/hero-slides/') })
  const [editing, setEditing] = useState<Slide | 'new' | null>(null)
  const setRows = (rows: Slide[]) => qc.setQueryData(['hero-slides'], rows)
  const reorder = useMutation({ mutationFn: (ids: number[]) => post<Slide[]>('/hero-slides/reorder/', { ids }), onSuccess: setRows })
  const remove = useMutation({
    mutationFn: (id: number) => api<Slide[]>(`/hero-slides/${id}/`, { method: 'DELETE' }),
    onSuccess: (r) => { setRows(r); toast('Slide removed') },
  })
  const move = (i: number, by: -1 | 1) => {
    const ids = data!.map((s) => s.id); const j = i + by
    ;[ids[i], ids[j]] = [ids[j], ids[i]]; reorder.mutate(ids)
  }
  return (
    <section className="card stack" aria-label="Homepage slides">
      <div className="spread"><h2 style={{ fontSize: 17 }}>Homepage slides</h2>
        <button type="button" className="btn btn--sm btn--primary" onClick={() => setEditing('new')}>Add slide</button></div>
      <p className="small muted" style={{ margin: 0 }}>Large images at the top of the home page. They save on their own, separately from the button at the top.</p>
      {!data ? <Skeleton /> : data.length === 0 ? <div className="empty">No slides. The home page shows a plain banner.</div> : data.map((s, i) => (
        <div key={s.id} className="spread" style={{ borderTop: '1px solid var(--border)', paddingTop: 10, gap: 12, opacity: s.is_active ? 1 : 0.6 }}>
          <div className="row" style={{ gap: 12 }}>
            {s.image && <img src={s.image} alt="" style={{ width: 96, height: 54, objectFit: 'cover', borderRadius: 6 }} />}
            <div><strong>{s.title}</strong><div className="small muted">{s.subtitle}{!s.is_active && ' · Hidden'}</div></div>
          </div>
          <div className="row" style={{ gap: 4 }}>
            <button type="button" className="btn btn--sm" aria-label="Move up" disabled={i === 0 || reorder.isPending} onClick={() => move(i, -1)}>↑</button>
            <button type="button" className="btn btn--sm" aria-label="Move down" disabled={i === data.length - 1 || reorder.isPending} onClick={() => move(i, 1)}>↓</button>
            <button type="button" className="btn btn--sm" onClick={() => setEditing(s)}>Edit</button>
            <button type="button" className="btn btn--sm btn--danger" onClick={() => { if (window.confirm(`Delete the slide “${s.title}”?`)) remove.mutate(s.id) }}>Delete</button>
          </div>
        </div>
      ))}
      {editing && <SlideForm key={editing === 'new' ? 'new' : editing.id} slide={editing === 'new' ? null : editing}
        onDone={(r) => { setRows(r); setEditing(null) }} onCancel={() => setEditing(null)} />}
    </section>
  )
}

function SlideForm({ slide, onDone, onCancel }: { slide: Slide | null; onDone: (r: Slide[]) => void; onCancel: () => void }) {
  const toast = useToast()
  const [d, setD] = useState(slide ? { title: slide.title, subtitle: slide.subtitle, button_text: slide.button_text, button_url: slide.button_url, is_active: slide.is_active } : EMPTY)
  const [file, setFile] = useState<File | null | undefined>(undefined)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      Object.entries(d).forEach(([k, v]) => fd.set(k, String(v)))
      if (file) fd.set('image', file)
      return slide ? api<Slide[]>(`/hero-slides/${slide.id}/`, { method: 'PATCH', body: fd }) : api<Slide[]>('/hero-slides/', { method: 'POST', body: fd })
    },
    onSuccess: (r) => { toast(slide ? 'Slide saved' : 'Slide added'); onDone(r) },
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors); else toast((e as Error).message, 'error') },
  })
  const noEnter = (e: React.KeyboardEvent) => { if (e.key === 'Enter') e.preventDefault() }
  return (
    <div className="stack" style={{ borderTop: '1px solid var(--border)', paddingTop: 14 }} onKeyDown={noEnter}>
      <strong>{slide ? 'Edit slide' : 'New slide'}</strong>
      <ImageField label="Image" current={slide?.image ?? null} file={file} onPick={(f) => setFile(f === null ? undefined : f)} hint="Wide, at least 1600 px across. Up to 5 MB." />
      {errors.image && <span className="field__error">{errors.image}</span>}
      <Input label="Heading" value={d.title} error={errors.title} onChange={(e) => setD({ ...d, title: e.target.value })} />
      <Input label="Subheading" value={d.subtitle} error={errors.subtitle} onChange={(e) => setD({ ...d, subtitle: e.target.value })} />
      <div className="grid-2">
        <Input label="Button text" value={d.button_text} error={errors.button_text} onChange={(e) => setD({ ...d, button_text: e.target.value })} />
        <Input label="Button link" value={d.button_url} error={errors.button_url} placeholder="/journals/jjel/" onChange={(e) => setD({ ...d, button_url: e.target.value })} />
      </div>
      <label className="check"><input type="checkbox" checked={d.is_active} onChange={(e) => setD({ ...d, is_active: e.target.checked })} /> Shown on the home page</label>
      <div className="row">
        <button type="button" className="btn btn--primary" disabled={m.isPending || !d.title.trim()} onClick={() => m.mutate()}>{slide ? 'Save slide' : 'Add slide'}</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  )
}
