import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, get, patch, post } from '../../api/client'
import { can, useMe } from '../../api/auth'
import type { Journal, Reviewer, ReviewerApplication, ReviewerPoolResponse, UserLite } from '../../api/types'
import {
  Dialog, ErrorNote, Input, PlusIcon, Skeleton, TagInput, TextArea, UserPicker, formatDate, useToast,
} from '../../components/ui'

const STATUS_PILL: Record<Reviewer['status'], string> = { ok: 'green', full: 'amber', leave: 'neutral', inactive: 'neutral' }

function useDebounced<T>(value: T, ms = 250) {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t) }, [value, ms])
  return v
}

export default function ReviewersPage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'apps' ? 'apps' : 'pool'
  const pool = useQuery({ queryKey: ['reviewers', 'all'], queryFn: () => get<ReviewerPoolResponse>('/reviewers/') })
  const apps = useQuery({ queryKey: ['applications', 'pending'], queryFn: () => get<ReviewerApplication[]>('/reviewer-applications/?status=pending') })
  const [adding, setAdding] = useState(false)

  if (pool.error instanceof ApiError && pool.error.status === 403) {
    return <div className="card">Only the Editor-in-Chief and Associate editors manage reviewers.</div>
  }

  const tabs = [
    { key: 'pool', label: 'Reviewer pool', count: pool.data?.reviewers.length },
    { key: 'apps', label: 'Applications', count: apps.data?.length },
  ]

  return (
    <>
      <div className="page-head">
        <div><h1>Reviewers</h1><p>Your pool of peer reviewers, their expertise and workload.</p></div>
        <button type="button" className="btn btn--primary" onClick={() => setAdding(true)}><PlusIcon />Add reviewer</button>
      </div>

      <div role="tablist" aria-label="Reviewer lists" style={{ display: 'flex', gap: 24, borderBottom: '1px solid var(--border)' }}>
        {tabs.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key}
            onClick={() => setParams(t.key === 'apps' ? { tab: 'apps' } : {}, { replace: true })}
            style={{
              font: 'inherit', fontWeight: 600, padding: '10px 2px', border: 0, background: 'transparent', cursor: 'pointer',
              borderBottom: `3px solid ${tab === t.key ? 'var(--ink)' : 'transparent'}`, marginBottom: -1,
              color: tab === t.key ? 'var(--ink)' : 'var(--ink-2)',
            }}>
            {t.label} <span className="pill pill--neutral" style={{ marginLeft: 4 }}>{t.count ?? '…'}</span>
          </button>
        ))}
      </div>

      {tab === 'pool' ? <Pool expertise={pool.data?.expertise ?? []} /> : <Applications />}
      {adding && <AddReviewerDialog expertise={pool.data?.expertise ?? []} onClose={() => setAdding(false)} />}
    </>
  )
}

/* ------------------------------------------------------------------- pool */

function Pool({ expertise }: { expertise: string[] }) {
  const [q, setQ] = useState('')
  const [tag, setTag] = useState('')
  const [avail, setAvail] = useState('')
  const [selected, setSelected] = useState<string | null>(null)
  const term = useDebounced(q)
  const qs = new URLSearchParams({ q: term, expertise: tag, availability: avail }).toString()
  const { data, isLoading, error } = useQuery({ queryKey: ['reviewers', qs], queryFn: () => get<ReviewerPoolResponse>(`/reviewers/?${qs}`) })
  const max = data?.max_active ?? 3
  const wide = !selected   // with the panel open, keep only the essential columns

  return (
    <>
      <div className="row" style={{ gap: 12 }}>
        <label style={{ flex: '1 1 280px' }}>
          <span className="sr-only">Search reviewers</span>
          <input className="input" type="search" placeholder="Search name, institution, expertise" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <label className="row" style={{ fontSize: 14, color: 'var(--ink-2)', gap: 8 }}>Expertise
          <select className="select" style={{ width: 'auto' }} value={tag} onChange={(e) => setTag(e.target.value)}>
            <option value="">Any</option>
            {expertise.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label className="row" style={{ fontSize: 14, color: 'var(--ink-2)', gap: 8 }}>Availability
          <select className="select" style={{ width: 'auto' }} value={avail} onChange={(e) => setAvail(e.target.value)}>
            <option value="">Any</option>
            <option value="ok">Available</option>
            <option value="full">At capacity</option>
            <option value="leave">On leave</option>
            <option value="inactive">Inactive</option>
          </select>
        </label>
      </div>
      <ErrorNote error={error} />

      <div className="columns">
        <div className="col-main" style={{ gap: 12 }}>
          <div className="card card--flush">
            <div className="table-wrap">
              <table className="table" style={{ minWidth: wide ? 820 : 0 }}>
                <thead>
                  <tr>
                    <th scope="col">Reviewer</th>{wide && <th scope="col">Expertise</th>}<th scope="col">Journals</th>
                    <th scope="col">Active</th>{wide && <><th scope="col">Completed</th><th scope="col">Avg. turnaround</th></>}
                    <th scope="col">Status</th><th scope="col"><span className="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody>
                  {isLoading && <tr><td colSpan={wide ? 8 : 5}><Skeleton /></td></tr>}
                  {data?.reviewers.map((r) => (
                    <tr key={r.key} className={selected === r.key ? 'is-selected' : ''}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{r.name}</div>
                        <div className="muted small">{r.affiliation || r.email}{r.kind === 'guest' && ' · guest'}</div>
                      </td>
                      {wide && <td><div className="chips">{r.expertise.slice(0, 3).map((t) => <span key={t} className="pill pill--neutral">{t}</span>)}
                        {r.expertise.length > 3 && <span className="small muted">+{r.expertise.length - 3}</span>}</div></td>}
                      <td style={{ whiteSpace: 'nowrap' }}>
                        {r.journals.length ? r.journals.map((j, i) => <span key={j.id} style={{ color: j.color, fontWeight: 600 }}>{i > 0 && ' · '}{j.short_name}</span>) : <span className="muted">—</span>}
                      </td>
                      <td style={{ whiteSpace: 'nowrap' }}>{r.active} / {max}</td>
                      {wide && <>
                        <td>{r.completed}</td>
                        <td style={{ whiteSpace: 'nowrap' }}>{r.turnaround_days === null ? '—' : `${r.turnaround_days} days`}</td>
                      </>}
                      <td><span className={`pill pill--${STATUS_PILL[r.status]}`}>{r.status_label}</span></td>
                      <td style={{ textAlign: 'right' }}><button type="button" className="btn btn--link" onClick={() => setSelected(r.key)}>View</button></td>
                    </tr>
                  ))}
                  {data?.reviewers.length === 0 && <tr><td colSpan={wide ? 8 : 5} className="empty">No reviewers match.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
          <p className="small muted">
            Each reviewer can hold up to {max} active reviews. Set leave dates here so editors don’t invite someone who is away.
          </p>
        </div>
        {selected && <ReviewerPanel key={selected} reviewerKey={selected} expertise={expertise} onClose={() => setSelected(null)} />}
      </div>
    </>
  )
}

function ReviewerPanel({ reviewerKey, expertise, onClose }: { reviewerKey: string; expertise: string[]; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const { data: me } = useMe()
  const [kind, id] = reviewerKey.split('-')
  const { data: r, isLoading, error } = useQuery({ queryKey: ['reviewer', reviewerKey], queryFn: () => get<Reviewer>(`/reviewers/${kind}/${id}/`) })
  const { data: journals } = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })
  const [d, setD] = useState<{ affiliation: string; expertise: string[]; journals: number[]; on_leave_until: string; is_active: boolean } | null>(null)

  useEffect(() => {
    if (r) setD({ affiliation: r.affiliation, expertise: r.expertise, journals: r.journals.map((j) => j.id), on_leave_until: r.on_leave_until ?? '', is_active: r.is_active })
  }, [r])

  const save = useMutation({
    mutationFn: () => patch<Reviewer>(`/reviewers/${kind}/${id}/`, {
      ...d, on_leave_until: d!.on_leave_until || null, ...(kind === 'user' ? { is_active: undefined } : {}),
    }),
    onSuccess: (row) => {
      qc.setQueryData(['reviewer', reviewerKey], row)
      qc.invalidateQueries({ queryKey: ['reviewers'] })
      toast(`Saved ${row.name}`)
    },
    onError: (e) => toast(e.message, 'error'),
  })
  const resend = useMutation({
    mutationFn: () => post(`/reviewers/guest/${id}/resend/`),
    onSuccess: () => toast('Invitation sent again'),
    onError: (e) => toast(e.message, 'error'),
  })

  if (isLoading || !d) return <div className="card col-side"><Skeleton /></div>
  if (error || !r) return <div className="col-side"><ErrorNote error={error} /></div>

  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate() }
  return (
    <form className="card col-side" style={{ padding: 24, alignSelf: 'flex-start', position: 'sticky', top: 24 }} onSubmit={submit} aria-labelledby="rv-h">
      <div className="spread" style={{ alignItems: 'flex-start' }}>
        <div>
          <h2 id="rv-h">{r.name}</h2>
          <div className="small muted">{r.email} · {r.kind === 'guest' ? 'Guest reviewer (no login)' : 'Has an account'}</div>
        </div>
        <button type="button" className="btn btn--link btn--sm" onClick={onClose} aria-label="Close panel">Close</button>
      </div>
      <div className="grid-3">
        <div className="stat"><div className="stat__label">Active</div><div className="stat__value">{r.active}/{r.max_active}</div></div>
        <div className="stat"><div className="stat__label">Completed</div><div className="stat__value">{r.completed}</div></div>
        <div className="stat"><div className="stat__label">Turnaround</div><div className="stat__value">{r.turnaround_days ?? '—'}{r.turnaround_days !== null && <span className="small"> d</span>}</div></div>
      </div>

      <Input label="Institution" value={d.affiliation} onChange={(e) => setD({ ...d, affiliation: e.target.value })} />
      <TagInput label="Expertise" value={d.expertise} options={expertise} onChange={(t) => setD({ ...d, expertise: t })} />
      <fieldset style={{ margin: 0, padding: 0, border: 0 }} className="stack">
        <legend style={{ fontSize: 14, fontWeight: 500, marginBottom: 8 }}>Reviews for</legend>
        <div className="row">
          {journals?.map((j) => (
            <label key={j.id} className="check" title={can(me, j.id, ['chief_editor', 'editor']) ? undefined : 'You don’t run review for this journal'}>
              <input type="checkbox" disabled={!can(me, j.id, ['chief_editor', 'editor'])} checked={d.journals.includes(j.id)} style={{ accentColor: j.color }}
                onChange={(e) => setD({ ...d, journals: e.target.checked ? [...d.journals, j.id] : d.journals.filter((x) => x !== j.id) })} />
              {j.short_name}
            </label>
          ))}
        </div>
      </fieldset>
      <Input label="On leave until" type="date" value={d.on_leave_until} hint="Leave empty when they’re available."
        onChange={(e) => setD({ ...d, on_leave_until: e.target.value })} />
      {r.kind === 'guest' && (
        <label className="check"><input type="checkbox" checked={d.is_active} onChange={(e) => setD({ ...d, is_active: e.target.checked })} />Can receive new review invitations</label>
      )}

      {r.recent && r.recent.length > 0 && (
        <div className="stack" style={{ gap: 6 }}>
          <h3 style={{ fontSize: 14 }}>Recent reviews</h3>
          {r.recent.map((a, i) => (
            <a key={i} href={`/console/submissions/${a.submission_id}`} className="spread small"
              style={{ padding: '8px 0', borderTop: '1px solid var(--divider)', color: 'var(--ink)', textDecoration: 'none', flexWrap: 'nowrap' }}>
              <span><strong>{a.manuscript}</strong> · {a.journal}{a.recommendation && ` · ${a.recommendation}`}</span>
              <span className="muted" style={{ whiteSpace: 'nowrap' }}>{a.status} · {formatDate(a.completed_at ?? a.assigned_at)}</span>
            </a>
          ))}
        </div>
      )}

      <div className="spread">
        {r.kind === 'guest'
          ? <button type="button" className="btn btn--sm" disabled={resend.isPending} onClick={() => resend.mutate()}>Resend invitation</button>
          : <span className="small muted">Name and login are managed in Users &amp; roles.</span>}
        <button type="submit" className="btn btn--primary" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save'}</button>
      </div>
    </form>
  )
}

/* ------------------------------------------------------------ add reviewer */

function AddReviewerDialog({ expertise, onClose }: { expertise: string[]; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const { data: me } = useMe()
  const { data: journals } = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })
  const mine = journals?.filter((j) => can(me, j.id, ['chief_editor', 'editor'])) ?? []
  const [mode, setMode] = useState<'guest' | 'user'>('guest')
  const [account, setAccount] = useState<UserLite[]>([])
  const [d, setD] = useState({ email: '', first_name: '', last_name: '', affiliation: '' })
  const [tags, setTags] = useState<string[]>([])
  const [picked, setPicked] = useState<number[]>([])
  const [errors, setErrors] = useState<Record<string, string>>({})
  useEffect(() => { if (mine.length === 1 && picked.length === 0) setPicked([mine[0].id]) }, [mine.length]) // eslint-disable-line

  const add = useMutation({
    mutationFn: () => post<Reviewer>('/reviewers/', {
      ...(mode === 'user' ? { user: account[0]?.id } : d),
      affiliation: d.affiliation, expertise: tags.join(', '), journals: picked,
    }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['reviewers'] })
      toast(r.invite_failed ? `Added ${r.name}, but the invitation email failed. Use “Resend invitation”.` :
        mode === 'guest' ? `Added ${r.name} and sent an invitation` : `Added ${r.name} to the pool`, r.invite_failed ? 'error' : 'ok')
      onClose()
    },
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors); else toast(e.message, 'error') },
  })

  return (
    <Dialog title="Add reviewer" onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); add.mutate() }}>
        <div role="tablist" className="segmented" aria-label="Reviewer type">
          <button type="button" role="tab" aria-selected={mode === 'guest'} onClick={() => setMode('guest')}>Invite by email</button>
          <button type="button" role="tab" aria-selected={mode === 'user'} onClick={() => setMode('user')}>Existing account</button>
        </div>
        {mode === 'guest' ? (
          <>
            <Input label="Email" type="email" required value={d.email} error={errors.email} onChange={(e) => setD({ ...d, email: e.target.value })} />
            <div className="grid-2">
              <Input label="First name" required value={d.first_name} error={errors.first_name} onChange={(e) => setD({ ...d, first_name: e.target.value })} />
              <Input label="Last name" value={d.last_name} onChange={(e) => setD({ ...d, last_name: e.target.value })} />
            </div>
            <p className="small muted">Guest reviewers don’t need an account: they get a private link by email.</p>
          </>
        ) : (
          <UserPicker label="Account" value={account} onChange={(u) => setAccount(u.slice(-1))} />
        )}
        <Input label="Institution" value={d.affiliation} onChange={(e) => setD({ ...d, affiliation: e.target.value })} />
        <TagInput label="Expertise" value={tags} options={expertise} onChange={setTags} />
        <fieldset style={{ margin: 0, padding: 0, border: 0 }} className="stack">
          <legend style={{ fontSize: 14, fontWeight: 500, marginBottom: 8 }}>Reviews for</legend>
          <div className="row">
            {mine.map((j) => (
              <label key={j.id} className="check">
                <input type="checkbox" checked={picked.includes(j.id)} style={{ accentColor: j.color }}
                  onChange={(e) => setPicked(e.target.checked ? [...picked, j.id] : picked.filter((x) => x !== j.id))} />{j.short_name}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn btn--primary" disabled={add.isPending || (mode === 'user' && !account.length)}>
            {mode === 'guest' ? 'Add and send invitation' : 'Add to pool'}
          </button>
        </div>
      </form>
    </Dialog>
  )
}

/* ----------------------------------------------------------- applications */

type Decision = 'approve' | 'more_info' | 'reject'

function Applications() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['applications', 'pending'], queryFn: () => get<ReviewerApplication[]>('/reviewer-applications/?status=pending'),
  })
  const [deciding, setDeciding] = useState<{ app: ReviewerApplication; decision: Decision } | null>(null)

  return (
    <div className="stack">
      <ErrorNote error={error} />
      {isLoading && <div className="card"><Skeleton /></div>}
      {data?.length === 0 && <div className="card empty">No applications waiting. New ones arrive from the public “Become a reviewer” form.</div>}
      {data?.map((a) => (
        <article key={a.id} className="card">
          <div className="spread" style={{ alignItems: 'flex-start' }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: 17 }}>{a.name}</div>
              <div className="small muted">{[a.position, a.affiliation].filter(Boolean).join(', ')} · {a.email}</div>
            </div>
            <span className="small muted">Applied {formatDate(a.created_at)}</span>
          </div>
          <dl style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 14, margin: 0 }}>
            <div><dt className="small muted">Wants to review</dt><dd style={{ margin: 0, fontWeight: 600 }}>
              {a.journals.length ? a.journals.map((j, i) => <span key={j.id} style={{ color: j.color }}>{i > 0 && ', '}{j.short_name}</span>) : 'Any journal'}</dd></div>
            <div><dt className="small muted">Expertise</dt><dd style={{ margin: 0 }}>{a.expertise.join(', ') || '—'}</dd></div>
            <div><dt className="small muted">Qualifications</dt><dd style={{ margin: 0 }}>{a.qualifications || '—'}</dd></div>
            <div><dt className="small muted">Documents</dt><dd style={{ margin: 0 }}>{a.cv_url ? <a href={a.cv_url} target="_blank" rel="noreferrer">CV</a> : 'No CV'}</dd></div>
          </dl>
          {a.statement && <p style={{ fontSize: 14, color: 'var(--ink-2)' }}>{a.statement}</p>}
          {a.review_notes && <div className="alert alert--info" style={{ whiteSpace: 'pre-wrap' }}>{a.review_notes}</div>}
          <div className="row">
            <button type="button" className="btn btn--success" onClick={() => setDeciding({ app: a, decision: 'approve' })}>Approve</button>
            <button type="button" className="btn" onClick={() => setDeciding({ app: a, decision: 'more_info' })}>Ask for more info</button>
            <button type="button" className="btn btn--danger" onClick={() => setDeciding({ app: a, decision: 'reject' })}>Decline</button>
          </div>
        </article>
      ))}
      {deciding && <DecisionDialog {...deciding} onClose={() => setDeciding(null)} />}
    </div>
  )
}

function DecisionDialog({ app, decision, onClose }: { app: ReviewerApplication; decision: Decision; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [kind, setKind] = useState<'approve_user' | 'approve_guest'>(app.existing_account ? 'approve_user' : 'approve_guest')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')
  const go = useMutation({
    mutationFn: () => post<{ message: string }>(`/reviewer-applications/${app.id}/decide/`, {
      decision: decision === 'approve' ? kind : decision, notes,
    }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['applications'] })
      qc.invalidateQueries({ queryKey: ['reviewers'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      toast(r.message); onClose()
    },
    onError: (e) => setError(e instanceof ApiError ? (e.fieldErrors.notes ?? e.message) : String(e)),
  })
  const title = decision === 'approve' ? `Approve ${app.name}` : decision === 'reject' ? `Decline ${app.name}` : `Ask ${app.name} for more information`

  return (
    <Dialog title={title} onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); go.mutate() }}>
        {decision === 'approve' && (
          <fieldset style={{ margin: 0, padding: 0, border: 0 }} className="stack">
            <legend className="sr-only">How should they review?</legend>
            <label className="check" style={{ alignItems: 'flex-start' }}>
              <input type="radio" name="kind" checked={kind === 'approve_user'} onChange={() => setKind('approve_user')} />
              <span><strong>With a login account</strong><br /><span className="small muted">
                {app.existing_account ? 'They already have an account; it gets the Reviewer role.' : 'They’ll get an email to set a password.'}</span></span>
            </label>
            <label className="check" style={{ alignItems: 'flex-start' }}>
              <input type="radio" name="kind" checked={kind === 'approve_guest'} onChange={() => setKind('approve_guest')} />
              <span><strong>As a guest reviewer</strong><br /><span className="small muted">No password; they review through a private emailed link.</span></span>
            </label>
          </fieldset>
        )}
        <TextArea label={decision === 'more_info' ? 'What do you need from them?' : 'Note to the applicant (optional)'}
          rows={4} required={decision === 'more_info'} value={notes} onChange={(e) => setNotes(e.target.value)}
          hint={decision === 'more_info' ? 'Sent by email. The application stays pending.' : 'Included in the email they receive.'} />
        {error && <div className="alert alert--error">{error}</div>}
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className={`btn ${decision === 'reject' ? 'btn--danger' : decision === 'approve' ? 'btn--success' : 'btn--primary'}`} disabled={go.isPending}>
            {decision === 'approve' ? 'Approve' : decision === 'reject' ? 'Decline and notify' : 'Send request'}
          </button>
        </div>
      </form>
    </Dialog>
  )
}
