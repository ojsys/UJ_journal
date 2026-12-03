import { useState } from 'react'
import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { get } from '../../api/client'
import type { Dashboard, Journal } from '../../api/types'
import { ErrorNote, Skeleton, formatDate } from '../../components/ui'

const DOT: Record<string, string> = {
  desk_check: '#15202B', decide: '#4B3A78', overdue: '#A3341B', applications: '#8A4A12', missing_pdf: '#8A4A12',
}
const STAGE: Record<string, [string, string]> = {
  new: ['#F1EFEB', '#3D4753'], review: ['#E4ECF5', '#1E4E79'], reviews_in: ['#E8E4F3', '#4B3A78'],
  revisions: ['#FBEBDD', '#8A4A12'], accepted: ['#E3F2E8', '#1D6B3F'], scheduled: ['#E3F2E8', '#1D6B3F'],
}

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

function ago(iso: string) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
  if (mins < 60) return `${Math.max(mins, 1)} min ago`
  if (mins < 60 * 24) return `${Math.round(mins / 60)} h ago`
  if (mins < 60 * 24 * 7) return `${Math.round(mins / 1440)} d ago`
  return formatDate(iso)
}

/** Links into the React app use the router; legacy Django pages are plain links. */
function SmartLink({ href, className, style, children }: {
  href: string; className?: string; style?: React.CSSProperties; children: React.ReactNode
}) {
  return href.startsWith('/console')
    ? <Link to={href} className={className} style={style}>{children}</Link>
    : <a href={href} className={className} style={style}>{children}</a>
}

export default function DashboardPage() {
  const [journal, setJournal] = useState('all')
  const [period, setPeriod] = useState('year')
  const { data: journals } = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard', journal, period],
    queryFn: () => get<Dashboard>(`/dashboard/?journal=${journal}&period=${period}`),
  })

  const s = data?.stats
  const tiles: [string, string, string?][] = s ? [
    ['Submissions received', String(s.submissions)],
    ['In review now', String(s.in_review)],
    ['Days to first decision', s.median_days_to_decision ?? '—', 'median'],
    ['Acceptance rate', s.acceptance_rate === null ? '—' : `${s.acceptance_rate}%`],
    ['Articles published', String(s.published)],
    ['PDF downloads', String(s.downloads)],
  ].map(([a, b, c]) => [a as string, String(b), c as string | undefined]) : []

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{greeting()}{data ? `, ${data.greeting_name}` : ''}</h1>
          <p>Here’s where {journals && journals.length === 1 ? journals[0].short_name : 'your journals'} stand today.</p>
        </div>
        <div className="row">
          {journals && journals.length > 1 && (
            <label className="row" style={{ fontSize: 14, color: 'var(--ink-2)', gap: 8 }}>Journal
              <select className="select" style={{ width: 'auto' }} value={journal} onChange={(e) => setJournal(e.target.value)}>
                <option value="all">All journals</option>
                {journals.map((j) => <option key={j.id} value={j.id}>{j.short_name}</option>)}
              </select>
            </label>
          )}
          <label className="row" style={{ fontSize: 14, color: 'var(--ink-2)', gap: 8 }}>Period
            <select className="select" style={{ width: 'auto' }} value={period} onChange={(e) => setPeriod(e.target.value)}>
              <option value="year">This year</option>
              <option value="12m">Last 12 months</option>
              <option value="all">All time</option>
            </select>
          </label>
        </div>
      </div>

      <ErrorNote error={error} />

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 12 }}>
        {isLoading && Array.from({ length: 6 }, (_, i) => <div key={i} className="card" style={{ padding: 18 }}><Skeleton lines={2} /></div>)}
        {tiles.map(([label, value, note]) => (
          <div key={label} className="card" style={{ padding: 18, gap: 0 }}>
            <div className="small muted">{label}</div>
            <div style={{ fontSize: 28, fontWeight: 600 }}>{value}</div>
            {note && <div className="muted" style={{ fontSize: 12 }}>{note}</div>}
          </div>
        ))}
      </div>

      {data && (
        <div className="columns" style={{ gap: 22 }}>
          <div className="col-main" style={{ gap: 22 }}>
            <section className="card" aria-labelledby="att-h" style={{ gap: 6 }}>
              <div className="spread" style={{ marginBottom: 6 }}>
                <h2 id="att-h">Needs your attention</h2>
                <a href="/console/submissions" style={{ fontSize: 14, fontWeight: 600 }}>Open queue →</a>
              </div>
              {data.tasks.length === 0 && <p className="muted" style={{ padding: '12px 0' }}>Nothing waiting. Nice.</p>}
              {data.tasks.map((t, i) => (
                <SmartLink key={i} href={t.href} style={{
                  display: 'grid', gridTemplateColumns: '12px minmax(0, 1fr) auto', gap: 14, alignItems: 'center',
                  padding: '14px 0', borderTop: '1px solid var(--divider)', textDecoration: 'none', color: 'var(--ink)',
                }}>
                  <span aria-hidden="true" style={{ width: 10, height: 10, borderRadius: '50%', background: DOT[t.kind] ?? '#15202B' }} />
                  <span style={{ display: 'flex', flexDirection: 'column' }}>
                    <span style={{ fontWeight: 600 }}>{t.title}</span>
                    <span className="small muted">{t.body}</span>
                  </span>
                  <span className="btn btn--sm" aria-hidden="true">{t.cta}</span>
                </SmartLink>
              ))}
            </section>

            <section className="card" aria-labelledby="pipe-h" style={{ gap: 14 }}>
              <h2 id="pipe-h">Pipeline by stage</h2>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(110px, 1fr))', gap: 8 }}>
                {data.stages.map((st) => {
                  const [bg, fg] = STAGE[st.key] ?? STAGE.new
                  return (
                    <a key={st.key} href={st.key === 'scheduled' ? '/console/issues' : `/console/submissions?tab=${({ new: 'new', review: 'review', reviews_in: 'review', revisions: 'revisions', accepted: 'accepted' } as Record<string, string>)[st.key] ?? 'active'}`}
                      style={{ textDecoration: 'none', background: bg, borderRadius: 10, padding: 14, display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <span style={{ fontSize: 24, fontWeight: 600, color: fg }}>{st.count}</span>
                      <span style={{ fontSize: 13, color: fg }}>{st.label}</span>
                    </a>
                  )
                })}
              </div>
            </section>

            <section className="card" aria-labelledby="top-h" style={{ gap: 6 }}>
              <h2 id="top-h" style={{ marginBottom: 6 }}>Most read articles</h2>
              {data.top.length === 0 && <p className="muted">No reads recorded yet in this period. Views and downloads of published articles are counted from now on.</p>}
              {data.top.map((a) => (
                <div key={a.id} style={{ display: 'grid', gridTemplateColumns: '70px minmax(0, 1fr) auto', gap: 14, alignItems: 'center', padding: '12px 0', borderTop: '1px solid var(--divider)', fontSize: 14 }}>
                  <span style={{ fontSize: 12, fontWeight: 600, color: a.color }}>{a.journal}</span>
                  <span style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
                    <a href={`/articles/${a.id}/`} style={{ fontWeight: 600, color: 'var(--ink)', textDecoration: 'none' }}>{a.title}</a>
                    <span className="muted">{a.issue}</span>
                  </span>
                  <span style={{ color: 'var(--ink-2)', whiteSpace: 'nowrap' }}>{a.views} views · {a.downloads} downloads</span>
                </div>
              ))}
            </section>
          </div>

          <div className="col-side" style={{ gap: 22 }}>
            <section className="card" aria-labelledby="next-h">
              <h2 id="next-h">Next issues</h2>
              {data.next_issues.length === 0 && <p className="muted">No draft issues. <Link to="/console/issues">Start one</Link>.</p>}
              {data.next_issues.map((i) => (
                <div key={i.id} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div className="spread" style={{ fontSize: 14 }}>
                    <span style={{ fontWeight: 600 }}><span style={{ color: i.color }}>{i.journal}</span> · {i.label}</span>
                    <span className="muted">{i.target_date ? `Target ${formatDate(i.target_date)}` : 'No target date'}</span>
                  </div>
                  <div role="progressbar" aria-valuenow={i.pct} aria-valuemin={0} aria-valuemax={100} aria-label={`${i.journal} ${i.label} readiness`}
                    style={{ height: 8, borderRadius: 4, background: 'var(--divider)', overflow: 'hidden' }}>
                    <div style={{ height: 8, width: `${i.pct}%`, background: i.color }} />
                  </div>
                  <div className="spread small muted">
                    <span>{i.ready} of {i.planned} articles ready</span>
                    <Link to={`/console/issues?journal=${i.journal_id}&issue=${i.id}`} style={{ fontWeight: 600 }}>Open issue</Link>
                  </div>
                </div>
              ))}
            </section>

            <section className="card" aria-labelledby="act-h" style={{ gap: 4 }}>
              <h2 id="act-h" style={{ marginBottom: 8 }}>Recent activity</h2>
              {data.activity.length === 0 && <p className="muted">No activity yet.</p>}
              {data.activity.map((e, i) => (
                <div key={i} className="spread" style={{ padding: '10px 0', borderTop: '1px solid var(--divider)', fontSize: 14, flexWrap: 'nowrap', alignItems: 'flex-start' }}>
                  <a href={e.href} style={{ color: 'var(--ink)', textDecoration: 'none' }}>{e.text}</a>
                  <span className="muted" style={{ whiteSpace: 'nowrap' }}>{ago(e.when)}</span>
                </div>
              ))}
            </section>

            <section style={{ background: 'var(--selected)', borderRadius: 12, padding: '20px 22px', display: 'flex', flexDirection: 'column', gap: 6 }}>
              <h2 style={{ fontSize: 15 }}>Payments</h2>
              <p style={{ fontSize: 14, color: '#22303D' }}>
                {data.payments.received_this_month} fee{data.payments.received_this_month === 1 ? '' : 's'} received this month via Paystack · {data.payments.pending} pending
              </p>
              <a href="/admin/journalapp/payment/" style={{ fontSize: 14, fontWeight: 600 }}>View payments →</a>
            </section>
          </div>
        </div>
      )}
    </>
  )
}
