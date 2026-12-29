import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, get, post, put } from '../../api/client'
import { useMe } from '../../api/auth'
import type { Journal, RoleChoice, RoleCode, User } from '../../api/types'
import {
  Dialog, ErrorNote, Input, PlusIcon, Skeleton, StatusPill, formatDate, initials, useToast,
} from '../../components/ui'

function useDebounced<T>(value: T, ms = 250) {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t) }, [value, ms])
  return v
}

export default function UsersPage() {
  const { data: me } = useMe()
  const [q, setQ] = useState('')
  const [role, setRole] = useState('')
  const [selected, setSelected] = useState<number | null>(null)
  const [inviting, setInviting] = useState(false)
  const term = useDebounced(q)

  const roles = useQuery({ queryKey: ['roles'], queryFn: () => get<RoleChoice[]>('/roles/') })
  const journals = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })
  const users = useQuery({
    queryKey: ['users', term, role],
    queryFn: () => get<User[]>(`/users/?q=${encodeURIComponent(term)}&role=${role}`),
  })

  useEffect(() => {
    if (selected === null && users.data?.[0]) setSelected(users.data[0].id)
  }, [users.data, selected])

  if (me && !me.is_super_admin) {
    return <div className="card">Only super admins can manage users and roles.</div>
  }

  const current = users.data?.find((u) => u.id === selected)
  const jColor = (id: number) => journals.data?.find((j) => j.id === id)?.color ?? '#3D4753'

  return (
    <>
      <div className="page-head">
        <div><h1>Users &amp; roles</h1><p>Anyone with an account. Roles are set per journal.</p></div>
        <button type="button" className="btn btn--primary" onClick={() => setInviting(true)}><PlusIcon />Invite user</button>
      </div>

      <div className="row" style={{ gap: 12 }}>
        <label style={{ flex: '1 1 280px' }}>
          <span className="sr-only">Search users</span>
          <input className="input" type="search" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <label className="row" style={{ fontSize: 14, color: 'var(--ink-2)', gap: 8 }}>Role
          <select className="select" style={{ width: 'auto' }} value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="">All roles</option>
            <option value="super_admin">Super admin</option>
            {roles.data?.map((r) => <option key={r.code} value={r.code}>{r.label}</option>)}
            <option value="author">Author only</option>
          </select>
        </label>
      </div>

      <div className="columns">
        <div className="col-main card card--flush">
          <ErrorNote error={users.error} />
          <div className="table-wrap">
            <table className="table" style={{ minWidth: 560 }}>
              <thead><tr><th scope="col">User</th><th scope="col">Roles</th><th scope="col">Last active</th><th scope="col">Status</th></tr></thead>
              <tbody>
                {users.isLoading && <tr><td colSpan={4}><Skeleton /></td></tr>}
                {users.data?.map((u) => (
                  <tr key={u.id} className={u.id === selected ? 'is-selected' : ''}>
                    <td>
                      <button type="button" aria-pressed={u.id === selected} onClick={() => setSelected(u.id)}
                        style={{ font: 'inherit', textAlign: 'left', border: 0, background: 'transparent', padding: 0, cursor: 'pointer', display: 'flex', flexDirection: 'column' }}>
                        <span style={{ fontWeight: 600, color: 'var(--ink)' }}>{u.name}</span>
                        <span className="muted small">{u.email}</span>
                      </button>
                    </td>
                    <td><RolePills user={u} color={jColor} /></td>
                    <td className="muted">{formatDate(u.last_login)}</td>
                    <td><StatusPill status={u.status} /></td>
                  </tr>
                ))}
                {users.data?.length === 0 && <tr><td colSpan={4} className="empty">No users match.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
        {current && journals.data && roles.data && (
          <PermissionsForm key={current.id} user={current} journals={journals.data} roles={roles.data} isSelf={current.id === me?.id} />
        )}
      </div>

      {inviting && <InviteDialog onClose={() => setInviting(false)} onInvited={(u) => { setInviting(false); setSelected(u.id) }} />}
    </>
  )
}

function RolePills({ user, color }: { user: User; color: (id: number) => string }) {
  if (!user.is_super_admin && user.roles.length === 0) return <span className="pill pill--neutral">Author</span>
  return (
    <div className="chips">
      {user.is_super_admin && <span className="pill pill--dark">{user.is_owner ? 'Owner' : 'Super admin'}</span>}
      {user.roles.map((r) => (
        <span key={`${r.journal}-${r.role}`} className="pill"
          style={{ background: `color-mix(in srgb, ${color(r.journal)} 12%, white)`, color: color(r.journal) }}>
          {r.journal_short} · {r.role_label}
        </span>
      ))}
    </div>
  )
}

function PermissionsForm({ user, journals, roles, isSelf }: {
  user: User; journals: Journal[]; roles: RoleChoice[]; isSelf: boolean
}) {
  const qc = useQueryClient()
  const toast = useToast()
  const [superAdmin, setSuperAdmin] = useState(user.is_super_admin)
  const [grid, setGrid] = useState<Set<string>>(new Set(user.roles.map((r) => `${r.journal}:${r.role}`)))
  const toggle = (j: number, r: RoleCode) => setGrid((g) => {
    const n = new Set(g); const k = `${j}:${r}`
    if (n.has(k)) n.delete(k); else n.add(k)
    return n
  })
  const dirty = superAdmin !== user.is_super_admin
    || grid.size !== user.roles.length
    || user.roles.some((r) => !grid.has(`${r.journal}:${r.role}`))

  const done = (u: User, msg: string) => {
    qc.invalidateQueries({ queryKey: ['users'] })
    qc.invalidateQueries({ queryKey: ['me'] })
    toast(msg.replace('{name}', u.name))
  }
  const save = useMutation({
    mutationFn: () => put<User>(`/users/${user.id}/roles/`, {
      is_super_admin: superAdmin,
      roles: [...grid].map((k) => { const [journal, role] = k.split(':'); return { journal: Number(journal), role } }),
    }),
    onSuccess: (u) => done(u, 'Saved roles for {name}'),
    onError: (e) => toast(e.message, 'error'),
  })
  const reset = useMutation({
    mutationFn: () => post(`/users/${user.id}/reset-password/`),
    onSuccess: () => toast(`Password link sent to ${user.email}`),
    onError: (e) => toast(e.message, 'error'),
  })
  const active = useMutation({
    mutationFn: () => post<User>(`/users/${user.id}/active/`, { is_active: !user.is_active }),
    onSuccess: (u) => done(u, u.is_active ? 'Reactivated {name}' : 'Deactivated {name}'),
    onError: (e) => toast(e.message, 'error'),
  })

  return (
    <form className="card col-side" style={{ padding: 24 }} aria-labelledby="perm-h"
      onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <div className="row" style={{ gap: 14 }}>
        <span className="avatar avatar--round" aria-hidden="true">{initials(user.name)}</span>
        <div>
          <h2 id="perm-h">{user.name}</h2>
          <div className="small muted">{user.email} · joined {formatDate(user.date_joined)}</div>
        </div>
      </div>

      <label className="check" style={{ alignItems: 'flex-start', padding: 14, background: 'var(--surface-2)', borderRadius: 10 }}>
        <input type="checkbox" checked={superAdmin} disabled={isSelf || user.is_owner} onChange={(e) => setSuperAdmin(e.target.checked)} />
        <span style={{ display: 'flex', flexDirection: 'column' }}>
          <span style={{ fontWeight: 600 }}>Super admin</span>
          <span className="small muted" style={{ fontWeight: 400 }}>
            {user.is_owner ? 'This person owns the site and also has the Django admin. Only that admin can change it.'
              : <>Full access to every journal, users, fees and site settings in this console. No access to the Django admin.{isSelf && ' You can’t remove this from yourself.'}</>}
          </span>
        </span>
      </label>

      <fieldset style={{ margin: 0, padding: 0, border: 0 }} className="stack" disabled={superAdmin}>
        <legend style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>Journal roles</legend>
        <div className="table-wrap" style={{ border: '1px solid var(--border)', borderRadius: 10 }}>
          <table className="table" style={{ minWidth: 0 }}>
            <thead><tr><th scope="col">Role</th>{journals.map((j) => <th key={j.id} scope="col" style={{ textAlign: 'center' }}>{j.short_name}</th>)}</tr></thead>
            <tbody>
              {roles.map((r) => (
                <tr key={r.code}>
                  <th scope="row" style={{ background: 'transparent', fontWeight: 400, borderTop: '1px solid var(--divider)' }}>
                    <span style={{ display: 'flex', flexDirection: 'column' }}>
                      <span style={{ fontWeight: 600, color: 'var(--ink)' }}>{r.label}</span>
                      <span className="small muted">{r.help}</span>
                    </span>
                  </th>
                  {journals.map((j) => (
                    <td key={j.id} style={{ textAlign: 'center', verticalAlign: 'middle' }}>
                      <input type="checkbox" style={{ width: 20, height: 20, accentColor: j.color }}
                        aria-label={`${r.label} for ${j.short_name}`}
                        checked={grid.has(`${j.id}:${r.code}`)} onChange={() => toggle(j.id, r.code)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted">
          {superAdmin ? 'Super admins already have every role; journal roles are kept for when access is reduced.' :
            'Every account can submit as an author. Reviewers see only manuscripts they are invited to.'}
        </p>
      </fieldset>

      <div className="spread">
        <div className="row">
          <button type="button" className="btn btn--sm" disabled={reset.isPending} onClick={() => reset.mutate()}>
            {user.status === 'Invited' ? 'Resend invite' : 'Reset password'}
          </button>
          {!isSelf && !user.is_owner && (
            <button type="button" className={`btn btn--sm ${user.is_active ? 'btn--danger' : ''}`} disabled={active.isPending}
              onClick={() => { if (!user.is_active || window.confirm(`Deactivate ${user.name}? They won’t be able to sign in.`)) active.mutate() }}>
              {user.is_active ? 'Deactivate' : 'Reactivate'}
            </button>
          )}
        </div>
        <button type="submit" className="btn btn--primary" disabled={!dirty || save.isPending}>Save roles</button>
      </div>
    </form>
  )
}

function InviteDialog({ onClose, onInvited }: { onClose: () => void; onInvited: (u: User) => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [d, setD] = useState({ email: '', first_name: '', last_name: '' })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const invite = useMutation({
    mutationFn: () => post<User>('/users/invite/', d),
    onSuccess: (u) => { qc.invalidateQueries({ queryKey: ['users'] }); toast(`Invitation sent to ${u.email}`); onInvited(u) },
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors); else toast(e.message, 'error') },
  })
  return (
    <Dialog title="Invite user" onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); invite.mutate() }}>
        <Input label="Email" type="email" required value={d.email} error={errors.email}
          onChange={(e) => setD({ ...d, email: e.target.value })} />
        <div className="grid-2">
          <Input label="First name" value={d.first_name} onChange={(e) => setD({ ...d, first_name: e.target.value })} />
          <Input label="Last name" value={d.last_name} onChange={(e) => setD({ ...d, last_name: e.target.value })} />
        </div>
        <p className="small muted">They’ll get an email with a link to set their password. Assign roles after inviting.</p>
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn btn--primary" disabled={invite.isPending}>Send invitation</button>
        </div>
      </form>
    </Dialog>
  )
}
