import { useState, type ReactNode } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, api, get, post } from '../../api/client'
import type { RoleChoice, UserLite } from '../../api/types'
import { ErrorNote, Input, Select, Skeleton, UserPicker, useToast } from '../../components/ui'
import RichText from '../../components/RichText'
import { ImageField } from './Settings'

type Page = { id: number; title: string; slug: string; content: string; order: number; show_in_nav: boolean; is_published: boolean }
type Guideline = { id: number; title: string; content: string; order: number }
type CheckItem = { id: number; text: string; help_text: string; required: boolean; is_active: boolean; order: number; responses: number }
type TeamRow = { id: number; role: string; role_label: string; user: UserLite }
type Profile = { about: string; description: string; published_by: string; contact_email: string; logo: string | null; cover_image: string | null }
type Content = {
  id: number; name: string; short_name: string; slug: string; color: string
  profile: Profile; pages: Page[]; guidelines: Guideline[]; checklist: CheckItem[]; team: TeamRow[]
}

const SECTIONS = [
  { id: 'profile', title: 'Profile', sub: 'About text, logo, cover, contact' },
  { id: 'pages', title: 'Policy pages', sub: 'Guides and policies on the journal site' },
  { id: 'guidelines', title: 'Guidelines', sub: 'Shown on the journal’s home page' },
  { id: 'checklist', title: 'Submission checklist', sub: 'What authors confirm' },
  { id: 'team', title: 'Team', sub: 'Who can work on this journal' },
] as const
type SectionId = (typeof SECTIONS)[number]['id']

function useErrors() {
  const [errors, setErrors] = useState<Record<string, string>>({})
  const toast = useToast()
  const onError = (e: unknown) => {
    if (e instanceof ApiError && e.status === 400) {
      const f = e.fieldErrors
      setErrors(f)
      if (!Object.keys(f).length || f.detail || f.non_field_errors || f['0']) toast(e.message, 'error')
    } else toast(e instanceof Error ? e.message : 'Something went wrong', 'error')
  }
  return { errors, setErrors, onError }
}

export default function JournalContentPage() {
  const { id = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const section = (params.get('section') as SectionId) || 'profile'
  const key = ['journal-content', id]
  const { data, isLoading, error } = useQuery({ queryKey: key, queryFn: () => get<Content>(`/journals/${id}/content/`) })
  const qc = useQueryClient()
  const patchData = (p: Partial<Content>) => qc.setQueryData<Content>(key, (old) => old && { ...old, ...p })

  return (
    <>
      <div className="page-head">
        <div>
          <div className="small"><Link to="/console/journals">Journals</Link> ›</div>
          <h1 style={data ? { color: data.color } : undefined}>{data?.name ?? 'Journal'}</h1>
          <p>The journal’s own pages, guidelines, checklist and team. Only its Editor-in-Chief and super admins can change them.</p>
        </div>
        {data && <a className="btn" href={`/journals/${data.slug}/`} target="_blank" rel="noreferrer">View site ↗</a>}
      </div>
      <ErrorNote error={error} />
      <div className="columns">
        <nav className="card" aria-label="Journal sections" style={{ flex: '0 1 260px', padding: 8, alignSelf: 'flex-start' }}>
          <div className="tpl-list">
            {SECTIONS.map((s) => (
              <button key={s.id} type="button" aria-current={section === s.id}
                onClick={() => setParams({ section: s.id }, { replace: true })}
                style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 2 }}>
                <span>{s.title}</span><span className="small muted" style={{ fontWeight: 400 }}>{s.sub}</span>
              </button>
            ))}
          </div>
        </nav>
        <div className="col-main" style={{ gap: 16 }}>
          {isLoading || !data ? <div className="card"><Skeleton lines={6} /></div> : (
            <>
              {section === 'profile' && <ProfileSection key={data.id} c={data} onSaved={(profile) => patchData({ profile })} />}
              {section === 'pages' && <PagesSection c={data} onRows={(pages) => patchData({ pages })} />}
              {section === 'guidelines' && <GuidelinesSection c={data} onRows={(guidelines) => patchData({ guidelines })} />}
              {section === 'checklist' && <ChecklistSection c={data} onRows={(checklist) => patchData({ checklist })} />}
              {section === 'team' && <TeamSection c={data} onRows={(team) => patchData({ team })} />}
            </>
          )}
        </div>
      </div>
    </>
  )
}

function Card({ title, children, aside }: { title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="card stack" aria-label={title}>
      <div className="spread"><h2 style={{ fontSize: 17 }}>{title}</h2>{aside}</div>
      {children}
    </section>
  )
}

/* --------------------------------------------------------------- profile */

function ProfileSection({ c, onSaved }: { c: Content; onSaved: (p: Profile) => void }) {
  const toast = useToast()
  const [d, setD] = useState({ about: c.profile.about, description: c.profile.description, published_by: c.profile.published_by, contact_email: c.profile.contact_email })
  const [files, setFiles] = useState<{ logo?: File | null; cover_image?: File | null }>({})
  const { errors, onError } = useErrors()
  const save = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      Object.entries(d).forEach(([k, v]) => fd.set(k, v))
      for (const k of ['logo', 'cover_image'] as const) {
        if (files[k]) fd.set(k, files[k]!)
        else if (files[k] === null) fd.set(`remove_${k}`, '1')
      }
      return api<Profile>(`/journals/${c.id}/content/`, { method: 'PATCH', body: fd })
    },
    onSuccess: (p) => { onSaved(p); setFiles({}); toast(`${c.short_name} profile saved`) },
    onError,
  })
  const pick = (k: 'logo' | 'cover_image') => (f: File | null | undefined) => {
    const next = { ...files }; if (f === undefined) delete next[k]; else next[k] = f; setFiles(next)
  }
  return (
    <form className="stack" style={{ gap: 16 }} onSubmit={(e) => { e.preventDefault(); save.mutate() }} noValidate>
      <Card title="About the journal">
        <RichText label="Aims and scope" toolbar="full" value={d.about} onChange={(about) => setD((x) => ({ ...x, about }))} minHeight={220}
          hint="The main text on the journal’s home page." error={errors.about} />
        <RichText label="Short description" value={d.description} onChange={(description) => setD((x) => ({ ...x, description }))} minHeight={90}
          hint="Used when the aims and scope are empty, and by search engines." />
      </Card>
      <Card title="Images">
        <div className="grid-2">
          <ImageField label="Logo" current={c.profile.logo} file={files.logo} onPick={pick('logo')} hint="Square-ish, up to 5 MB. Shown on journal cards." />
          <ImageField label="Cover image" current={c.profile.cover_image} file={files.cover_image} onPick={pick('cover_image')} hint="Wide image for the journal header, up to 5 MB." />
        </div>
        {(errors.logo || errors.cover_image) && <div className="alert alert--error">{errors.logo || errors.cover_image}</div>}
      </Card>
      <Card title="Publisher and contact">
        <div className="grid-2">
          <Input label="Published by" value={d.published_by} placeholder="Department of English, University of Jos"
            onChange={(e) => setD({ ...d, published_by: e.target.value })} />
          <Input label="Contact email" type="email" value={d.contact_email} error={errors.contact_email}
            onChange={(e) => setD({ ...d, contact_email: e.target.value })} />
        </div>
      </Card>
      <div><button type="submit" className="btn btn--primary" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save profile'}</button></div>
    </form>
  )
}

/* ------------------------------------------------- shared list controls */

function useListOps<T extends { id: number }>(base: string, listPath: string, onRows: (rows: T[]) => void) {
  const toast = useToast()
  const reorder = useMutation({
    mutationFn: (ids: number[]) => post<T[]>(`${listPath}reorder/`, { ids }),
    onSuccess: onRows, onError: (e: Error) => toast(e.message, 'error'),
  })
  const move = (rows: T[], i: number, by: -1 | 1) => {
    const ids = rows.map((r) => r.id)
    const j = i + by
    if (j < 0 || j >= ids.length) return
    ;[ids[i], ids[j]] = [ids[j], ids[i]]
    reorder.mutate(ids)
  }
  const remove = useMutation({
    mutationFn: (id: number) => api<T[]>(`${base}${id}/`, { method: 'DELETE' }),
    onSuccess: (rows) => { onRows(rows); toast('Removed') }, onError: (e: Error) => toast(e.message, 'error'),
  })
  return { move, remove, busy: reorder.isPending || remove.isPending }
}

function RowTools({ i, n, onMove, onEdit, onDelete, busy }: {
  i: number; n: number; onMove: (by: -1 | 1) => void; onEdit: () => void; onDelete: () => void; busy: boolean
}) {
  return (
    <div className="row" style={{ gap: 4, flexShrink: 0 }}>
      <button type="button" className="btn btn--sm" aria-label="Move up" disabled={busy || i === 0} onClick={() => onMove(-1)}>↑</button>
      <button type="button" className="btn btn--sm" aria-label="Move down" disabled={busy || i === n - 1} onClick={() => onMove(1)}>↓</button>
      <button type="button" className="btn btn--sm" onClick={onEdit}>Edit</button>
      <button type="button" className="btn btn--sm btn--danger" disabled={busy} onClick={onDelete}>Delete</button>
    </div>
  )
}

/* ------------------------------------------------------------- pages */

function PagesSection({ c, onRows }: { c: Content; onRows: (r: Page[]) => void }) {
  const [editing, setEditing] = useState<Page | 'new' | null>(null)
  const ops = useListOps<Page>('/journal-pages/', `/journals/${c.id}/pages/`, onRows)
  return (
    <>
      <Card title="Policy pages" aside={<button type="button" className="btn btn--primary btn--sm" onClick={() => setEditing('new')}>Add page</button>}>
        <p className="small muted" style={{ margin: 0 }}>Submission guides, review and open-access policies, and so on. Pages shown in navigation appear as tabs on the journal site.</p>
        {c.pages.length === 0 && <div className="empty">No pages yet.</div>}
        {c.pages.map((p, i) => (
          <div key={p.id} className="spread" style={{ borderTop: '1px solid var(--border)', paddingTop: 10, gap: 12 }}>
            <div>
              <strong>{p.title}</strong>
              <div className="small muted">
                <a href={`/journals/${c.slug}/p/${p.slug}/`} target="_blank" rel="noreferrer">/p/{p.slug}/</a>
                {!p.is_published && ' · Hidden'}{p.is_published && !p.show_in_nav && ' · Not in navigation'}
              </div>
            </div>
            <RowTools i={i} n={c.pages.length} busy={ops.busy} onMove={(by) => ops.move(c.pages, i, by)} onEdit={() => setEditing(p)}
              onDelete={() => { if (window.confirm(`Delete “${p.title}”? Its web address will stop working.`)) ops.remove.mutate(p.id) }} />
          </div>
        ))}
      </Card>
      {editing && <PageForm key={editing === 'new' ? 'new' : editing.id} c={c} page={editing === 'new' ? null : editing}
        onDone={(rows) => { onRows(rows); setEditing(null) }} onCancel={() => setEditing(null)} />}
    </>
  )
}

function PageForm({ c, page, onDone, onCancel }: { c: Content; page: Page | null; onDone: (r: Page[]) => void; onCancel: () => void }) {
  const toast = useToast()
  const [d, setD] = useState({ title: page?.title ?? '', slug: page?.slug ?? '', content: page?.content ?? '', show_in_nav: page?.show_in_nav ?? true, is_published: page?.is_published ?? true })
  const { errors, onError } = useErrors()
  const m = useMutation({
    mutationFn: () => page ? api<Page[]>(`/journal-pages/${page.id}/`, { method: 'PATCH', body: d }) : post<Page[]>(`/journals/${c.id}/pages/`, d),
    onSuccess: (rows) => { toast(page ? 'Page saved' : 'Page added'); onDone(rows) }, onError,
  })
  return (
    <form className="card stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
      <h2 style={{ fontSize: 17 }}>{page ? `Edit “${page.title}”` : 'New page'}</h2>
      <div className="grid-2">
        <Input label="Title" required value={d.title} error={errors.title} onChange={(e) => setD({ ...d, title: e.target.value })} />
        <Input label="Web address" value={d.slug} error={errors.slug} placeholder="Made from the title"
          hint={`/journals/${c.slug}/p/${d.slug || '…'}/`} onChange={(e) => setD({ ...d, slug: e.target.value })} />
      </div>
      <RichText label="Content" toolbar="full" required value={d.content} error={errors.content} minHeight={280} onChange={(content) => setD((x) => ({ ...x, content }))} />
      <label className="check"><input type="checkbox" checked={d.is_published} onChange={(e) => setD({ ...d, is_published: e.target.checked })} /> Published</label>
      <label className="check"><input type="checkbox" checked={d.show_in_nav} onChange={(e) => setD({ ...d, show_in_nav: e.target.checked })} /> Show in the journal’s navigation</label>
      <div className="row">
        <button type="submit" className="btn btn--primary" disabled={m.isPending || !d.title.trim()}>{page ? 'Save page' : 'Add page'}</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

/* -------------------------------------------------------- guidelines */

function GuidelinesSection({ c, onRows }: { c: Content; onRows: (r: Guideline[]) => void }) {
  const [editing, setEditing] = useState<Guideline | 'new' | null>(null)
  const ops = useListOps<Guideline>('/guidelines/', `/journals/${c.id}/guidelines/`, onRows)
  return (
    <>
      <Card title="Guidelines" aside={<button type="button" className="btn btn--primary btn--sm" onClick={() => setEditing('new')}>Add guideline</button>}>
        <p className="small muted" style={{ margin: 0 }}>Short sections such as author guidelines or formatting rules, listed on the journal’s home page.</p>
        {c.guidelines.length === 0 && <div className="empty">No guidelines yet.</div>}
        {c.guidelines.map((g, i) => (
          <div key={g.id} className="spread" style={{ borderTop: '1px solid var(--border)', paddingTop: 10, gap: 12 }}>
            <strong>{g.title}</strong>
            <RowTools i={i} n={c.guidelines.length} busy={ops.busy} onMove={(by) => ops.move(c.guidelines, i, by)} onEdit={() => setEditing(g)}
              onDelete={() => { if (window.confirm(`Delete “${g.title}”?`)) ops.remove.mutate(g.id) }} />
          </div>
        ))}
      </Card>
      {editing && <GuidelineForm key={editing === 'new' ? 'new' : editing.id} c={c} g={editing === 'new' ? null : editing}
        onDone={(rows) => { onRows(rows); setEditing(null) }} onCancel={() => setEditing(null)} />}
    </>
  )
}

function GuidelineForm({ c, g, onDone, onCancel }: { c: Content; g: Guideline | null; onDone: (r: Guideline[]) => void; onCancel: () => void }) {
  const toast = useToast()
  const [d, setD] = useState({ title: g?.title ?? '', content: g?.content ?? '' })
  const { errors, onError } = useErrors()
  const m = useMutation({
    mutationFn: () => g ? api<Guideline[]>(`/guidelines/${g.id}/`, { method: 'PATCH', body: d }) : post<Guideline[]>(`/journals/${c.id}/guidelines/`, d),
    onSuccess: (rows) => { toast(g ? 'Guideline saved' : 'Guideline added'); onDone(rows) }, onError,
  })
  return (
    <form className="card stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
      <h2 style={{ fontSize: 17 }}>{g ? `Edit “${g.title}”` : 'New guideline'}</h2>
      <Input label="Title" required value={d.title} error={errors.title} onChange={(e) => setD({ ...d, title: e.target.value })} />
      <RichText label="Content" toolbar="full" required value={d.content} error={errors.content} onChange={(content) => setD((x) => ({ ...x, content }))} />
      <div className="row">
        <button type="submit" className="btn btn--primary" disabled={m.isPending || !d.title.trim()}>{g ? 'Save' : 'Add guideline'}</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

/* --------------------------------------------------------- checklist */

function ChecklistSection({ c, onRows }: { c: Content; onRows: (r: CheckItem[]) => void }) {
  const toast = useToast()
  const [editing, setEditing] = useState<CheckItem | 'new' | null>(null)
  const ops = useListOps<CheckItem>('/checklist/', `/journals/${c.id}/checklist/`, onRows)
  const remove = useMutation({
    mutationFn: (id: number) => api<{ kept: boolean; items: CheckItem[] }>(`/checklist/${id}/`, { method: 'DELETE' }),
    onSuccess: (r) => { onRows(r.items); toast(r.kept ? 'Authors have answered this item, so it was hidden from new submissions instead of deleted.' : 'Item removed') },
    onError: (e: Error) => toast(e.message, 'error'),
  })
  return (
    <>
      <Card title="Submission checklist" aside={<button type="button" className="btn btn--primary btn--sm" onClick={() => setEditing('new')}>Add item</button>}>
        <p className="small muted" style={{ margin: 0 }}>Authors tick these when they submit. Required items must be ticked before the manuscript can be sent.</p>
        {c.checklist.length === 0 && <div className="empty">No checklist. Authors can submit without confirming anything.</div>}
        {c.checklist.map((it, i) => (
          <div key={it.id} className="spread" style={{ borderTop: '1px solid var(--border)', paddingTop: 10, gap: 12, opacity: it.is_active ? 1 : 0.6 }}>
            <div>
              <div>{it.text}</div>
              <div className="small muted">
                {it.required ? 'Required' : 'Optional'}{!it.is_active && ' · Hidden'}
                {it.responses > 0 && ` · answered on ${it.responses} submission${it.responses === 1 ? '' : 's'}`}
              </div>
            </div>
            <RowTools i={i} n={c.checklist.length} busy={ops.busy || remove.isPending} onMove={(by) => ops.move(c.checklist, i, by)} onEdit={() => setEditing(it)}
              onDelete={() => { if (window.confirm('Remove this checklist item?')) remove.mutate(it.id) }} />
          </div>
        ))}
      </Card>
      {editing && <CheckForm key={editing === 'new' ? 'new' : editing.id} c={c} it={editing === 'new' ? null : editing}
        onDone={(rows) => { onRows(rows); setEditing(null) }} onCancel={() => setEditing(null)} />}
    </>
  )
}

function CheckForm({ c, it, onDone, onCancel }: { c: Content; it: CheckItem | null; onDone: (r: CheckItem[]) => void; onCancel: () => void }) {
  const toast = useToast()
  const [d, setD] = useState({ text: it?.text ?? '', help_text: it?.help_text ?? '', required: it?.required ?? true, is_active: it?.is_active ?? true })
  const { errors, onError } = useErrors()
  const m = useMutation({
    mutationFn: () => it ? api<CheckItem[]>(`/checklist/${it.id}/`, { method: 'PATCH', body: d }) : post<CheckItem[]>(`/journals/${c.id}/checklist/`, d),
    onSuccess: (rows) => { toast(it ? 'Item saved' : 'Item added'); onDone(rows) }, onError,
  })
  return (
    <form className="card stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
      <h2 style={{ fontSize: 17 }}>{it ? 'Edit item' : 'New checklist item'}</h2>
      {it && it.responses > 0 && <div className="alert alert--info">Authors who already submitted keep the wording they confirmed.</div>}
      <Input label="Statement the author confirms" required maxLength={500} value={d.text} error={errors.text}
        placeholder="The manuscript follows the journal’s formatting guide." onChange={(e) => setD({ ...d, text: e.target.value })} />
      <Input label="Note under the item (optional)" maxLength={500} value={d.help_text} error={errors.help_text} onChange={(e) => setD({ ...d, help_text: e.target.value })} />
      <label className="check"><input type="checkbox" checked={d.required} onChange={(e) => setD({ ...d, required: e.target.checked })} /> Required to submit</label>
      <label className="check"><input type="checkbox" checked={d.is_active} onChange={(e) => setD({ ...d, is_active: e.target.checked })} /> Shown to authors</label>
      <div className="row">
        <button type="submit" className="btn btn--primary" disabled={m.isPending || !d.text.trim()}>{it ? 'Save item' : 'Add item'}</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

/* -------------------------------------------------------------- team */

function TeamSection({ c, onRows }: { c: Content; onRows: (r: TeamRow[]) => void }) {
  const toast = useToast()
  const roles = useQuery({ queryKey: ['roles'], queryFn: () => get<RoleChoice[]>('/roles/') })
  const [users, setUsers] = useState<UserLite[]>([])
  const [role, setRole] = useState('editor')
  const { errors, setErrors, onError } = useErrors()
  const add = useMutation({
    mutationFn: async () => {
      let rows: TeamRow[] = c.team
      for (const u of users) rows = await post<TeamRow[]>(`/journals/${c.id}/team/`, { user_id: u.id, role })
      return rows
    },
    onSuccess: (rows) => { onRows(rows); setUsers([]); setErrors({}); toast('Team updated') }, onError,
  })
  const remove = useMutation({
    mutationFn: (id: number) => api<TeamRow[]>(`/journals/${c.id}/team/${id}/`, { method: 'DELETE' }),
    onSuccess: (rows) => { onRows(rows); toast('Role removed') },
    onError: (e: Error) => toast(e.message, 'error'),
  })
  const label = (code: string) => roles.data?.find((r) => r.code === code)
  return (
    <>
      <Card title={`${c.short_name} team`}>
        {c.team.length === 0 && <div className="empty">Nobody has a role on this journal yet.</div>}
        {c.team.map((r) => (
          <div key={r.id} className="spread" style={{ borderTop: '1px solid var(--border)', paddingTop: 10, gap: 12 }}>
            <div><strong>{r.user.name}</strong><div className="small muted">{r.user.email}</div></div>
            <div className="row" style={{ gap: 8 }}>
              <span className="pill pill--neutral">{r.role_label}</span>
              <button type="button" className="btn btn--sm btn--danger" disabled={remove.isPending}
                onClick={() => { if (window.confirm(`Remove ${r.user.name} as ${r.role_label}?`)) remove.mutate(r.id) }}>Remove</button>
            </div>
          </div>
        ))}
      </Card>
      <form className="card stack" onSubmit={(e) => { e.preventDefault(); add.mutate() }}>
        <h2 style={{ fontSize: 17 }}>Give someone a role</h2>
        <UserPicker label="People (they need an account)" value={users} onChange={setUsers} />
        {errors.user_id && <span className="field__error">{errors.user_id}</span>}
        <Select label="Role" value={role} onChange={(e) => setRole(e.target.value)} hint={label(role)?.help}>
          {roles.data?.map((r) => <option key={r.code} value={r.code}>{r.label}</option>)}
        </Select>
        <div><button type="submit" className="btn btn--primary" disabled={!users.length || add.isPending}>Add to team</button></div>
      </form>
    </>
  )
}
