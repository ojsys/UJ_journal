import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, get, patch, post } from '../../api/client'
import { can, CONTENT, useMe } from '../../api/auth'
import type { Journal, UserLite } from '../../api/types'
import { ErrorNote, Input, PlusIcon, Skeleton, StatusPill, TextArea, UserPicker, useToast } from '../../components/ui'

const COLORS = [
  { value: '#1E4E79', label: 'Blue' },
  { value: '#9A3B22', label: 'Terracotta' },
  { value: '#1F5C4A', label: 'Green' },
  { value: '#5B3C7A', label: 'Purple' },
]

type Draft = {
  name: string; abbreviation: string; slug: string; issn_print: string; issn_online: string
  tagline: string; color: string; is_active: boolean
}
const EMPTY: Draft = {
  name: '', abbreviation: '', slug: '', issn_print: '', issn_online: '', tagline: '',
  color: COLORS[0].value, is_active: true,
}

const slugify = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

export default function JournalsPage() {
  const { data: me } = useMe()
  const { data: journals, isLoading, error } = useQuery({
    queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/'),
  })
  const [editing, setEditing] = useState<Journal | 'new' | null>(null)

  useEffect(() => {
    if (editing === null && me?.is_super_admin) setEditing('new')
  }, [me, editing])

  return (
    <>
      <div className="page-head">
        <div><h1>Journals</h1><p>Each journal has its own volumes, issues, editors and look.</p></div>
        {me?.is_super_admin && (
          <button type="button" className="btn btn--primary" onClick={() => setEditing('new')}>
            <PlusIcon />Add journal
          </button>
        )}
      </div>

      <div className="columns">
        <div className="col-main" style={{ gap: 16 }}>
          <ErrorNote error={error} />
          {isLoading && <div className="card"><Skeleton /></div>}
          {journals?.map((j) => (
            <JournalCard key={j.id} journal={j}
              canEdit={can(me, j.id, CONTENT)}
              onEdit={() => setEditing(j)} />
          ))}
          {journals?.length === 0 && <div className="card empty">No journals yet.</div>}
        </div>
        {editing && (
          <JournalForm
            key={editing === 'new' ? 'new' : editing.id}
            journal={editing === 'new' ? null : editing}
            onDone={() => setEditing(me?.is_super_admin ? 'new' : null)}
          />
        )}
      </div>
    </>
  )
}

function JournalCard({ journal: j, canEdit, onEdit }: { journal: Journal; canEdit: boolean; onEdit: () => void }) {
  return (
    <div className="card">
      <div className="spread" style={{ alignItems: 'flex-start' }}>
        <div className="row" style={{ gap: 14 }}>
          <span className="avatar" style={{ background: j.color, fontSize: j.short_name.length > 4 ? 11 : 13 }} aria-hidden="true">
            {j.short_name.length <= 6 ? j.short_name : j.short_name.slice(0, 3).toUpperCase()}
          </span>
          <div>
            <div style={{ fontWeight: 600, fontSize: 17 }}>{j.name}</div>
            <div className="small muted">
              /{j.slug}/{j.issn_print && ` · ISSN ${j.issn_print}`}{j.issn_online && ` · eISSN ${j.issn_online}`}
            </div>
          </div>
        </div>
        <StatusPill status={j.is_active ? 'Active' : 'Hidden'} />
      </div>
      <div className="grid-3">
        <div className="stat"><div className="stat__label">Volumes</div><div className="stat__value">{j.volume_count}</div></div>
        <div className="stat"><div className="stat__label">Issues</div><div className="stat__value">{j.issue_count}</div></div>
        <div className="stat"><div className="stat__label">Articles</div><div className="stat__value">{j.article_count}</div></div>
      </div>
      <div className="row">
        <Link className="btn btn--primary btn--sm" style={{ minHeight: 40 }} to={`/console/issues?journal=${j.id}`}>Manage volumes &amp; issues</Link>
        {canEdit && <button type="button" className="btn btn--sm" style={{ minHeight: 40 }} onClick={onEdit}>Edit details</button>}
        {canEdit && <Link className="btn btn--sm" style={{ minHeight: 40 }} to={`/console/journals/${j.id}`}>Pages, checklist &amp; team</Link>}
        <Link className="btn btn--sm" style={{ minHeight: 40 }} to={`/console/board?journal=${j.id}`}>Editorial board</Link>
        <a className="btn btn--link" href={`/journals/${j.slug}/`} target="_blank" rel="noreferrer">View site ↗</a>
      </div>
    </div>
  )
}

function JournalForm({ journal, onDone }: { journal: Journal | null; onDone: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [d, setD] = useState<Draft>(journal ? {
    name: journal.name, abbreviation: journal.abbreviation, slug: journal.slug,
    issn_print: journal.issn_print, issn_online: journal.issn_online, tagline: journal.tagline,
    color: journal.color, is_active: journal.is_active,
  } : EMPTY)
  const [slugTouched, setSlugTouched] = useState(!!journal)
  const [editors, setEditors] = useState<UserLite[]>([])
  const [errors, setErrors] = useState<Record<string, string>>({})

  const save = useMutation({
    mutationFn: () => journal
      ? patch<Journal>(`/journals/${journal.id}/`, d)
      : post<Journal>('/journals/', { ...d, editor_ids: editors.map((u) => u.id) }),
    onSuccess: (j) => {
      qc.invalidateQueries({ queryKey: ['journals'] })
      qc.invalidateQueries({ queryKey: ['me'] })
      toast(journal ? `Saved ${j.short_name}` : `Created ${j.short_name}`)
      setErrors({})
      if (!journal) { setD(EMPTY); setEditors([]); setSlugTouched(false) }
      onDone()
    },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors)
      else toast(e.message, 'error')
    },
  })

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => ({ ...x, [k]: v }))
  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate() }

  return (
    <form className="card col-side" style={{ padding: 24 }} onSubmit={submit} aria-labelledby="jf-h">
      <h2 id="jf-h" style={{ fontSize: 18 }}>{journal ? `Edit ${journal.short_name}` : 'Add journal'}</h2>
      <Input label="Journal name" required value={d.name} error={errors.name}
        placeholder="e.g. Jos Journal of Written and Oral Literature"
        onChange={(e) => { set('name', e.target.value); if (!slugTouched) set('slug', slugify(d.abbreviation || e.target.value)) }} />
      <div className="grid-2">
        <Input label="Abbreviation" value={d.abbreviation} error={errors.abbreviation} placeholder="JOJWOL"
          onChange={(e) => { set('abbreviation', e.target.value); if (!slugTouched) set('slug', slugify(e.target.value || d.name)) }} />
        <Input label="URL slug" required value={d.slug} error={errors.slug} placeholder="jojwol"
          onChange={(e) => { setSlugTouched(true); set('slug', slugify(e.target.value)) }} />
        <Input label="ISSN (print)" value={d.issn_print} error={errors.issn_print} placeholder="0000-0000"
          onChange={(e) => set('issn_print', e.target.value)} />
        <Input label="ISSN (online)" value={d.issn_online} error={errors.issn_online} placeholder="0000-0000"
          onChange={(e) => set('issn_online', e.target.value)} />
      </div>
      <TextArea label="Short description" rows={3} value={d.tagline} error={errors.tagline} maxLength={255}
        hint="One line shown under the journal name." onChange={(e) => set('tagline', e.target.value)} />
      <fieldset style={{ margin: 0, padding: 0, border: 0 }} className="stack">
        <legend style={{ fontSize: 14, fontWeight: 500, marginBottom: 8 }}>Journal colour</legend>
        <div className="row">
          {COLORS.map((c) => (
            <label key={c.value} title={c.label} style={{
              width: 44, height: 44, borderRadius: 10, background: c.value, display: 'flex',
              alignItems: 'center', justifyContent: 'center', cursor: 'pointer',
              outline: d.color === c.value ? '3px solid #15202B' : 'none', outlineOffset: 2,
            }}>
              <input type="radio" name="color" aria-label={c.label} checked={d.color === c.value}
                onChange={() => set('color', c.value)} style={{ accentColor: '#fff' }} />
            </label>
          ))}
        </div>
      </fieldset>
      {!journal && <UserPicker label="Assign editors (Editor-in-Chief)" value={editors} onChange={setEditors} />}
      <label className="check"><input type="checkbox" checked={d.is_active} onChange={(e) => set('is_active', e.target.checked)} /> Show on public site</label>
      <div className="form-actions">
        {journal && <button type="button" className="btn" onClick={onDone}>Cancel</button>}
        <button type="submit" className="btn btn--primary" disabled={save.isPending}>
          {save.isPending ? 'Saving…' : journal ? 'Save changes' : 'Create journal'}
        </button>
      </div>
    </form>
  )
}
