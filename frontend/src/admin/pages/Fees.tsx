import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, get, put } from '../../api/client'
import type { JournalFeeRow, PaymentsResponse } from '../../api/types'
import { Dialog, ErrorNote, Input, Skeleton, TextArea, formatDate, useToast } from '../../components/ui'

const STATUS: Record<string, [string, string]> = {
  success: ['Paid', 'green'], pending: ['Waiting', 'amber'], waived: ['Waived', 'blue'], failed: ['Not completed', 'neutral'],
}
const money = (cur: string, n: string) => `${cur} ${Number(n).toLocaleString('en-NG', { minimumFractionDigits: 2 })}`

export default function FeesPage() {
  const [f, setF] = useState({ journal: '', kind: '', status: '', q: '' })
  const [page, setPage] = useState(1)
  const [term, setTerm] = useState('')
  const [editing, setEditing] = useState<JournalFeeRow | null>(null)
  useEffect(() => { const t = setTimeout(() => { setF((x) => (x.q === term ? x : { ...x, q: term })); setPage(1) }, 250); return () => clearTimeout(t) }, [term])
  const { data, error } = useQuery({
    queryKey: ['payments', f, page], placeholderData: keepPreviousData,
    queryFn: () => get<PaymentsResponse>(`/payments/?${new URLSearchParams({ ...f, page: String(page) })}`),
  })
  const pick = (k: keyof typeof f) => (e: { target: { value: string } }) => { setF({ ...f, [k]: e.target.value }); setPage(1) }
  if (error instanceof ApiError && error.status === 403) return <div className="card">Only super admins, Editors-in-Chief and managing editors can see payments.</div>
  if (!data) return error ? <ErrorNote error={error} /> : <div className="card"><Skeleton lines={6} /></div>
  const submissionOn = data.fees.some((x) => x.submission_active)
  return (
    <>
      <div className="page-head"><div><h1>Fees &amp; payments</h1><p>What each journal charges authors, and what they’ve paid.</p></div></div>
      <ErrorNote error={error} />
      {!data.online && (
        <div className="alert alert--info">Online payment isn’t connected, so authors can’t pay yet.
          {submissionOn && ' Processing fees are not charged until it is.'}{data.can_edit_fees && <> See <Link to="/console/settings?section=payments">Site settings → Payments</Link>.</>}</div>
      )}

      <section className="card card--flush" aria-label="Fees">
        <div className="table-wrap">
          <table className="table" style={{ minWidth: 640 }}>
            <thead><tr><th scope="col">Journal</th><th scope="col">Processing fee<div className="small muted" style={{ fontWeight: 400 }}>on submission</div></th>
              <th scope="col">Publication fee<div className="small muted" style={{ fontWeight: 400 }}>on acceptance</div></th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
            <tbody>
              {data.fees.map((x) => (
                <tr key={x.journal}>
                  <td><strong style={{ color: x.color }}>{x.short_name}</strong><div className="small muted">{x.name}</div></td>
                  <td>{x.submission_active ? money(x.currency, x.submission_amount) : <span className="muted">None</span>}</td>
                  <td>{x.is_active && Number(x.amount) > 0 ? money(x.currency, x.amount) : <span className="muted">None</span>}</td>
                  <td style={{ textAlign: 'right' }}>
                    <a className="btn btn--sm btn--link" href={`/journals/${x.slug}/fees/`} target="_blank" rel="noreferrer">Public page ↗</a>
                    {data.can_edit_fees && <button type="button" className="btn btn--sm" onClick={() => setEditing(x)}>Change<span className="sr-only"> {x.short_name} fees</span></button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="spread">
        <h2 style={{ fontSize: 20 }}>Payments</h2>
        <span className="small muted">Received: <strong style={{ color: 'var(--ink)' }}>{data.received.map((r) => `${r.currency} ${r.total}`).join(' · ') || 'nothing yet'}</strong></span>
      </div>
      <div className="row" style={{ gap: 12 }}>
        <label style={{ flex: '1 1 240px' }}><span className="sr-only">Search payments</span>
          <input className="input" type="search" placeholder="Author, manuscript ID or reference" value={term} onChange={(e) => setTerm(e.target.value)} /></label>
        <Filter label="Journal" value={f.journal} onChange={pick('journal')} options={data.fees.map((x) => [String(x.journal), x.short_name])} />
        <Filter label="Fee" value={f.kind} onChange={pick('kind')} options={[['submission', 'Processing'], ['publication', 'Publication']]} />
        <Filter label="Status" value={f.status} onChange={pick('status')} options={Object.entries(STATUS).map(([k, [l]]) => [k, `${l} (${data.counts[k] ?? 0})`])} />
      </div>
      <section className="card card--flush" aria-label="Payments">
        <div className="table-wrap">
          <table className="table" style={{ minWidth: 760 }}>
            <thead><tr><th scope="col">Manuscript</th><th scope="col">Author</th><th scope="col">Fee</th><th scope="col">Amount</th><th scope="col">Status</th><th scope="col">Date</th></tr></thead>
            <tbody>
              {data.results.map((p) => {
                const [label, tone] = STATUS[p.status] ?? [p.status, 'neutral']
                return (
                  <tr key={p.id}>
                    <td><Link to={`/console/submissions/${p.submission}`}>{p.manuscript_id}</Link><div className="small" style={{ color: p.journal.color }}>{p.journal.short_name}</div></td>
                    <td>{p.author}</td>
                    <td>{p.kind}<div className="small muted mono">{p.reference}</div></td>
                    <td>{p.amount}</td>
                    <td><span className={`pill pill--${tone}`}>{label}</span>
                      {p.status === 'waived' && <div className="small muted">{p.waived_by}{p.waiver_reason && `: ${p.waiver_reason}`}</div>}</td>
                    <td className="muted">{formatDate(p.paid_at ?? p.created_at)}</td>
                  </tr>
                )
              })}
              {data.results.length === 0 && <tr><td colSpan={6} className="empty">{term || f.journal || f.kind || f.status ? 'No payments match.' : 'No payments yet.'}</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      {data.pages > 1 && (
        <div className="row" style={{ justifyContent: 'center' }}>
          <button type="button" className="btn btn--sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span className="small muted">Page {data.page} of {data.pages}</span>
          <button type="button" className="btn btn--sm" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}
      {editing && <FeeDialog fee={editing} onClose={() => setEditing(null)} />}
    </>
  )
}

function Filter({ label, value, onChange, options }: { label: string; value: string; onChange: (e: { target: { value: string } }) => void; options: string[][] }) {
  return (
    <label className="row" style={{ fontSize: 14, color: 'var(--ink-2)', gap: 8 }}>{label}
      <select className="select" style={{ width: 'auto' }} value={value} onChange={onChange}>
        <option value="">All</option>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select></label>
  )
}

function FeeDialog({ fee, onClose }: { fee: JournalFeeRow; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [d, setD] = useState({ amount: fee.amount, is_active: fee.is_active, submission_amount: fee.submission_amount, submission_active: fee.submission_active, note: fee.note })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const save = useMutation({
    mutationFn: () => put<JournalFeeRow>(`/settings/fees/${fee.journal}/`, d),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ['payments'] }); toast(`${r.short_name} fees saved`); onClose() },
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors); else toast(e.message, 'error') },
  })
  return (
    <Dialog title={`${fee.short_name} fees`} onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); save.mutate() }} noValidate>
        <label className="check"><input type="checkbox" checked={d.submission_active} onChange={(e) => setD({ ...d, submission_active: e.target.checked })} /> Charge a processing fee on submission</label>
        {d.submission_active && <Input label={`Processing fee (${fee.currency})`} inputMode="decimal" value={d.submission_amount} error={errors.submission_amount}
          hint="Editors see the manuscript as “Awaiting fee” until it’s paid or waived." onChange={(e) => setD({ ...d, submission_amount: e.target.value })} />}
        <label className="check"><input type="checkbox" checked={d.is_active} onChange={(e) => setD({ ...d, is_active: e.target.checked })} /> Charge a publication fee on acceptance</label>
        {d.is_active && <Input label={`Publication fee (${fee.currency})`} inputMode="decimal" value={d.amount} error={errors.amount}
          hint="Asked for once a manuscript is accepted, before it’s published." onChange={(e) => setD({ ...d, amount: e.target.value })} />}
        <TextArea label="Note for authors (optional)" rows={3} maxLength={1000} value={d.note} onChange={(e) => setD({ ...d, note: e.target.value })}
          hint="Shown on the journal’s public fees page, for example who can ask for a waiver." />
        <p className="small muted" style={{ margin: 0 }}>A new processing fee applies to manuscripts submitted from now on. A new publication fee applies to every manuscript not yet asked to pay.</p>
        <div className="form-actions"><button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn btn--primary" disabled={save.isPending}>Save fees</button></div>
      </form>
    </Dialog>
  )
}
