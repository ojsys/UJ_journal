import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError, del, get, post } from '../../api/client'
import type { Board, BoardMember, BoardRole, Journal, UserLite } from '../../api/types'
import { ErrorNote, Input, Select, Skeleton, UserPicker, useToast } from '../../components/ui'
import RichText from '../../components/RichText'

const TITLES = ['', 'Prof.', 'Dr.', 'Mr.', 'Mrs.', 'Ms.', 'Rev.']

type Selection = { id: number } | { newRole: BoardRole } | null

export default function BoardPage() {
  const [params, setParams] = useSearchParams()
  const { data: journals } = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })
  const journalId = Number(params.get('journal')) || journals?.[0]?.id
  const journal = journals?.find((j) => j.id === journalId)
  const [sel, setSel] = useState<Selection>(null)

  const board = useQuery({
    queryKey: ['board', journalId], queryFn: () => get<Board>(`/journals/${journalId}/board/`), enabled: !!journalId,
  })

  // Pick the first member once loaded (or when switching journals).
  useEffect(() => {
    if (sel === null && board.data) {
      const first = board.data.groups.flatMap((g) => g.members)[0]
      if (first) setSel({ id: first.id })
    }
  }, [board.data, sel])

  const pickJournal = (id: number) => { setParams({ journal: String(id) }, { replace: true }); setSel(null) }
  const members = board.data?.groups.flatMap((g) => g.members) ?? []
  const current = sel && 'id' in sel ? members.find((m) => m.id === sel.id) : undefined
  const canEdit = !!board.data?.can_edit

  return (
    <>
      <div className="page-head">
        <div><h1>Editorial board</h1><p>Shown on each journal’s public “Editorial board” page, in this order.</p></div>
        <div className="row" style={{ gap: 12 }}>
          {journals && journals.length > 1 && (
            <div role="tablist" aria-label="Journal" className="segmented">
              {journals.map((j) => (
                <button key={j.id} type="button" role="tab" aria-selected={j.id === journalId} onClick={() => pickJournal(j.id)}>
                  <span className="swatch" style={{ background: j.color }} aria-hidden="true" />{j.short_name}
                </button>
              ))}
            </div>
          )}
          {journal && <a href={`/journals/${journal.slug}/editorial-board/`} target="_blank" rel="noreferrer" style={{ fontSize: 14, fontWeight: 600 }}>Preview on site ↗</a>}
        </div>
      </div>

      <ErrorNote error={board.error} />
      {board.isLoading && <div className="card"><Skeleton /></div>}

      {board.data && journal && (
        <div className="columns">
          <div className="col-main" style={{ gap: 16 }}>
            {canEdit && <p className="small muted">Drag members to reorder within a group, or focus one and press Alt + ↑/↓.</p>}
            {board.data.groups.map((g) => (
              <BoardGroup key={g.role} journalId={journal.id} group={g} canEdit={canEdit}
                selected={sel} onSelect={setSel} />
            ))}
          </div>
          {(current || (sel && 'newRole' in sel)) && (
            <MemberForm
              key={current ? current.id : `new-${(sel as { newRole: BoardRole }).newRole}`}
              journal={journal} member={current ?? null}
              defaultRole={current ? current.board_role : (sel as { newRole: BoardRole }).newRole}
              groups={board.data.groups.map((g) => ({ role: g.role, label: g.label }))}
              canEdit={canEdit}
              onSaved={(m) => setSel({ id: m.id })}
              onRemoved={() => setSel(null)}
              onCancel={() => setSel(null)}
            />
          )}
        </div>
      )}
    </>
  )
}

/* ------------------------------------------------------------------ group */

function BoardGroup({ journalId, group, canEdit, selected, onSelect }: {
  journalId: number; group: Board['groups'][number]; canEdit: boolean
  selected: Selection; onSelect: (s: Selection) => void
}) {
  const qc = useQueryClient()
  const toast = useToast()
  const [order, setOrder] = useState(group.members)
  const dragId = useRef<number | null>(null)
  useEffect(() => setOrder(group.members), [group.members])

  const save = useMutation({
    mutationFn: (ids: number[]) => post(`/journals/${journalId}/board/reorder/`, { ids }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['board', journalId] }),
    onError: (e) => { toast(e.message, 'error'); setOrder(group.members) },
  })

  const move = (from: number, to: number) => {
    if (to < 0 || to >= order.length || from === to) return
    const next = [...order]
    const [m] = next.splice(from, 1)
    next.splice(to, 0, m)
    setOrder(next)
    save.mutate(next.map((x) => x.id))
  }

  const onKey = (e: KeyboardEvent, i: number) => {
    if (!canEdit || !e.altKey) return
    if (e.key === 'ArrowUp') { e.preventDefault(); move(i, i - 1) }
    if (e.key === 'ArrowDown') { e.preventDefault(); move(i, i + 1) }
  }

  if (!canEdit && order.length === 0) return null

  return (
    <section className="card" style={{ padding: '18px 20px', gap: 6 }} aria-label={group.label}>
      <div className="spread" style={{ marginBottom: 4 }}>
        <h2 style={{ fontSize: 15 }}>{group.label} <span className="muted" style={{ fontWeight: 400 }}>· {order.length}</span></h2>
        {canEdit && <button type="button" className="btn btn--sm" onClick={() => onSelect({ newRole: group.role })}>+ Add</button>}
      </div>
      {order.length === 0 && <p className="small muted">No one listed.</p>}
      {order.map((m, i) => {
        const on = !!selected && 'id' in selected && selected.id === m.id
        return (
          <button key={m.id} type="button" aria-pressed={on} onClick={() => onSelect({ id: m.id })}
            onKeyDown={(e) => onKey(e, i)}
            draggable={canEdit}
            onDragStart={() => { dragId.current = m.id }}
            onDragOver={(e) => { if (dragId.current !== null) e.preventDefault() }}
            onDrop={(e) => {
              e.preventDefault()
              const from = order.findIndex((x) => x.id === dragId.current)
              dragId.current = null
              if (from >= 0) move(from, i)
            }}
            style={{
              font: 'inherit', textAlign: 'left', border: 0, borderRadius: 10, padding: '10px 10px',
              background: on ? 'var(--selected)' : 'transparent', color: 'var(--ink)', cursor: 'pointer',
              display: 'grid', gridTemplateColumns: `${canEdit ? '16px ' : ''}40px minmax(0, 1fr) auto`, gap: 12, alignItems: 'center',
              opacity: m.is_active ? 1 : 0.55,
            }}>
            {canEdit && (
              <svg width="16" height="16" viewBox="0 0 24 24" fill="#8C8478" aria-hidden="true" style={{ cursor: 'grab' }}>
                {[6, 12, 18].flatMap((y) => [9, 15].map((x) => <circle key={`${x}${y}`} cx={x} cy={y} r="1.6" />))}
              </svg>
            )}
            <Avatar member={m} size={40} />
            <span style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
              <span style={{ fontWeight: 600 }}>{m.display_name}{!m.is_active && <span className="muted" style={{ fontWeight: 400 }}> · hidden</span>}</span>
              <span className="small muted" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {[m.position !== group.label ? m.position : '', m.affiliation, m.country].filter(Boolean).join(', ')}
              </span>
            </span>
            <span className="small" style={{ fontWeight: 600, color: m.user ? 'var(--green)' : 'var(--muted)', whiteSpace: 'nowrap' }}>
              {m.user ? 'Has account' : 'Listing only'}
            </span>
          </button>
        )
      })}
    </section>
  )
}

function Avatar({ member, size, src }: { member?: BoardMember | null; size: number; src?: string | null }) {
  const url = src !== undefined ? src : member?.photo_url
  return url
    ? <img src={url} alt="" width={size} height={size} style={{ borderRadius: '50%', objectFit: 'cover', width: size, height: size }} />
    : <span aria-hidden="true" className="avatar avatar--round" style={{ width: size, height: size }}>{member?.initials ?? '+'}</span>
}

/* ------------------------------------------------------------------- form */

function MemberForm({ journal, member, defaultRole, groups, canEdit, onSaved, onRemoved, onCancel }: {
  journal: Journal; member: BoardMember | null; defaultRole: BoardRole
  groups: { role: BoardRole; label: string }[]; canEdit: boolean
  onSaved: (m: BoardMember) => void; onRemoved: () => void; onCancel: () => void
}) {
  const qc = useQueryClient()
  const toast = useToast()
  const [d, setD] = useState({
    title: member?.title ?? 'Dr.', name: member?.name ?? '', board_role: member?.board_role ?? defaultRole,
    position: member?.position ?? '', affiliation: member?.affiliation ?? '', country: member?.country ?? 'Nigeria',
    orcid: member?.orcid ?? '', email: member?.email ?? '', bio: member?.bio ?? '',
    is_active: member?.is_active ?? true,
  })
  const [linked, setLinked] = useState<UserLite[]>(member?.user ? [{ id: member.user, name: member.user_name!, email: member.user_email! }] : [])
  const [linkOn, setLinkOn] = useState(!!member?.user)
  const [photo, setPhoto] = useState<File | null>(null)
  const [removePhoto, setRemovePhoto] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const objectUrl = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo])
  useEffect(() => () => { if (objectUrl) URL.revokeObjectURL(objectUrl) }, [objectUrl])
  const previewUrl: string | null = objectUrl ?? (removePhoto ? null : member?.photo_url ?? null)

  const set = <K extends keyof typeof d>(k: K, v: (typeof d)[K]) => setD((x) => ({ ...x, [k]: v }))
  const groupLabel = groups.find((g) => g.role === d.board_role)?.label ?? ''
  const grants: Partial<Record<BoardRole, string>> = {
    editor_in_chief: 'Editor-in-Chief', managing_editor: 'Managing editor', associate_editor: 'Associate editor',
  }

  const save = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      fd.set('journal', String(journal.id))
      for (const [k, v] of Object.entries(d)) fd.set(k, String(v))
      fd.set('user', linkOn && linked[0] ? String(linked[0].id) : '')
      if (photo) fd.set('photo', photo)
      if (removePhoto && !photo) fd.set('remove_photo', 'true')
      return member
        ? api<BoardMember>(`/board/${member.id}/`, { method: 'PATCH', body: fd })
        : api<BoardMember>('/board/', { method: 'POST', body: fd })
    },
    onSuccess: (m) => {
      qc.invalidateQueries({ queryKey: ['board', journal.id] })
      if (m.grants_role) qc.invalidateQueries({ queryKey: ['users'] })
      toast(member ? `Saved ${m.display_name}` : `Added ${m.display_name}`)
      setErrors({})
      onSaved(m)
    },
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors); else toast(e.message, 'error') },
  })
  const remove = useMutation({
    mutationFn: () => del(`/board/${member!.id}/`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['board', journal.id] }); toast('Removed from board'); onRemoved() },
    onError: (e) => toast(e.message, 'error'),
  })

  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate() }

  return (
    <form className="card col-side" style={{ padding: 24, alignSelf: 'flex-start', position: 'sticky', top: 24 }}
      aria-labelledby="ed-h" onSubmit={submit}>
      <div className="spread">
        <h2 id="ed-h" style={{ fontSize: 18 }}>{member ? 'Edit member' : 'Add member'}</h2>
        <span className="small muted">{groupLabel}</span>
      </div>
      <fieldset disabled={!canEdit} style={{ border: 0, padding: 0, margin: 0 }} className="stack">
        <div className="row" style={{ gap: 14 }}>
          <Avatar member={member} size={64} src={previewUrl} />
          <label className="btn btn--sm" style={{ cursor: 'pointer' }}>
            {previewUrl ? 'Change photo' : 'Upload photo'}
            <input type="file" accept="image/*" className="sr-only" onChange={(e) => {
              const f = e.target.files?.[0]
              if (f && f.size > 5 * 1024 * 1024) { toast('The photo must be 5 MB or smaller', 'error'); return }
              if (f) { setPhoto(f); setRemovePhoto(false) }
            }} />
          </label>
          {previewUrl && <button type="button" className="btn btn--link btn--sm" onClick={() => { setPhoto(null); setRemovePhoto(true) }}>Remove</button>}
        </div>
        {errors.photo && <span className="field__error">{errors.photo}</span>}
        <div style={{ display: 'grid', gridTemplateColumns: '110px minmax(0, 1fr)', gap: 12 }}>
          <Select label="Title" value={d.title} onChange={(e) => set('title', e.target.value)}>
            {TITLES.map((t) => <option key={t} value={t}>{t || '—'}</option>)}
          </Select>
          <Input label="Full name" required value={d.name} error={errors.name} onChange={(e) => set('name', e.target.value)} />
        </div>
        <div className="grid-2">
          <Select label="Board role" value={d.board_role} onChange={(e) => set('board_role', e.target.value as BoardRole)}>
            {groups.map((g) => <option key={g.role} value={g.role}>{g.label}</option>)}
          </Select>
          <Input label="Position shown" value={d.position} placeholder="Defaults to the role" error={errors.position}
            onChange={(e) => set('position', e.target.value)} />
        </div>
        <Input label="Affiliation" value={d.affiliation} placeholder="Department, Institution" onChange={(e) => set('affiliation', e.target.value)} />
        <div className="grid-2">
          <Input label="Country" value={d.country} onChange={(e) => set('country', e.target.value)} />
          <Input label="ORCID iD" value={d.orcid} placeholder="0000-0000-0000-0000" error={errors.orcid} onChange={(e) => set('orcid', e.target.value)} />
        </div>
        <Input label="Email" type="email" value={d.email} error={errors.email} hint="Shown on the public board page as a contact link." onChange={(e) => set('email', e.target.value)} />
        <RichText label="Short bio" value={d.bio} minHeight={100} maxWords={150} hint="Shown on the public board page."
          onChange={(html) => set('bio', html)} />
        <div className="stack" style={{ gap: 8, padding: 14, background: 'var(--surface-2)', borderRadius: 10 }}>
          <label className="check"><input type="checkbox" checked={linkOn} onChange={(e) => setLinkOn(e.target.checked)} />Link to a user account</label>
          {linkOn && (linked.length
            ? <div className="chips"><span className="chip">{linked[0].name} · {linked[0].email}
                <button type="button" aria-label="Unlink account" onClick={() => setLinked([])}>×</button></span></div>
            : <UserPicker label="Account" value={linked} onChange={(u) => setLinked(u.slice(-1))} />)}
          <p className="small muted">
            {grants[d.board_role]
              ? `Linked members get the ${grants[d.board_role]} role on ${journal.short_name}. Unlinking doesn’t remove it — change roles in Users & roles.`
              : 'This board role carries no admin access. Unlinked members are listed on the site only.'}
          </p>
        </div>
        <label className="check"><input type="checkbox" checked={d.is_active} onChange={(e) => set('is_active', e.target.checked)} />Show on the public board</label>
      </fieldset>
      {canEdit ? (
        <div className="spread">
          {member
            ? <button type="button" className="btn btn--danger" disabled={remove.isPending}
                onClick={() => { if (window.confirm(`Remove ${member.display_name} from the board?`)) remove.mutate() }}>Remove from board</button>
            : <button type="button" className="btn" onClick={onCancel}>Cancel</button>}
          <button type="submit" className="btn btn--primary" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save'}</button>
        </div>
      ) : <p className="small muted">Only the Editor-in-Chief can change this board.</p>}
    </form>
  )
}
