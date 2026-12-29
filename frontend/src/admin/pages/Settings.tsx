import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, get, patch, post } from '../../api/client'
import HeroSlides from './HeroSlides'
import Indexing from './Indexing'
import type { SiteSettingsData, SiteSettingsResponse } from '../../api/types'
import { ErrorNote, Input, Skeleton, TextArea, useToast } from '../../components/ui'

const SECTIONS = [
  { id: 'general', title: 'General', sub: 'Name, logo, contact, footer' },
  { id: 'review', title: 'Submission & review', sub: 'IDs, deadlines, limits' },
  { id: 'payments', title: 'Payments', sub: 'Paystack connection' },
  { id: 'email', title: 'Email', sub: 'Sender and provider' },
  { id: 'integrations', title: 'Integrations', sub: 'Google, analytics, DOIs' },
  { id: 'backups', title: 'Backups & export', sub: 'Data safety' },
]

type Draft = Omit<SiteSettingsData, 'logo' | 'favicon'>
type Files = { logo?: File | null; favicon?: File | null }

export default function SettingsPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const { data, isLoading, error } = useQuery({ queryKey: ['settings'], queryFn: () => get<SiteSettingsResponse>('/settings/') })
  const [params] = useSearchParams()
  const [d, setD] = useState<Draft | null>(null)
  const [files, setFiles] = useState<Files>({})
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [section, setSection] = useState(() => SECTIONS.find((s) => s.id === params.get('section'))?.id ?? 'general')

  useEffect(() => {
    if (data) { const { logo: _l, favicon: _f, ...rest } = data.settings; setD(rest); setFiles({}) }
  }, [data])

  const dirty = useMemo(() => {
    if (!d || !data) return false
    return Object.keys(files).length > 0 || (Object.keys(d) as (keyof Draft)[]).some((k) => d[k] !== data.settings[k])
  }, [d, data, files])

  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault() }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const save = useMutation({
    mutationFn: () => {
      if (Object.keys(files).length === 0) return patch<SiteSettingsResponse>('/settings/', d)
      const fd = new FormData()
      Object.entries(d!).forEach(([k, v]) => fd.append(k, String(v)))
      for (const f of ['logo', 'favicon'] as const) {
        if (files[f] === null) fd.append(`remove_${f}`, 'true')
        else if (files[f]) fd.append(f, files[f]!)
      }
      return patch<SiteSettingsResponse>('/settings/', fd)
    },
    onSuccess: (r) => { qc.setQueryData(['settings'], r); setErrors({}); toast('Settings saved') },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 400) {
        setErrors(e.fieldErrors)
        const first = Object.keys(e.fieldErrors)[0]
        const owner = FIELD_SECTION[first]
        if (owner) setSection(owner)
        toast('Some settings need fixing', 'error')
      } else toast(e.message, 'error')
    },
  })

  if (error instanceof ApiError && error.status === 403) return <div className="card">Only super admins can change site settings.</div>

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => (x ? { ...x, [k]: v } : x))

  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      <div className="page-head">
        <div><h1>Site settings</h1><p>Super admins only. Changes apply to every journal.</p></div>
        <div className="row">
          {dirty && <span className="small muted">Unsaved changes</span>}
          <button type="submit" className="btn btn--primary" disabled={!dirty || save.isPending}>{save.isPending ? 'Saving…' : 'Save changes'}</button>
        </div>
      </div>
      <ErrorNote error={error} />
      <div className="columns">
        <nav className="card" aria-label="Settings sections" style={{ flex: '0 1 260px', padding: 8, alignSelf: 'flex-start' }}>
          <div className="tpl-list">
            {SECTIONS.map((s) => (
              <button key={s.id} type="button" aria-current={section === s.id} onClick={() => setSection(s.id)}
                style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 2 }}>
                <span>{s.title}</span><span className="small muted" style={{ fontWeight: 400 }}>{s.sub}</span>
              </button>
            ))}
          </div>
        </nav>
        <div className="col-main" style={{ gap: 16 }}>
          {(isLoading || !d || !data) ? <div className="card"><Skeleton lines={6} /></div> : (
            <>
              {section === 'general' && <General d={d} set={set} errors={errors} data={data} files={files} setFiles={setFiles} />}
              {section === 'review' && <Review d={d} set={set} errors={errors} />}
              {section === 'payments' && <Payments data={data} />}
              {section === 'email' && <Email d={d} set={set} errors={errors} data={data} />}
              {section === 'integrations' && <Integrations d={d} set={set} errors={errors} data={data} />}
              {section === 'backups' && <Backups />}
            </>
          )}
        </div>
      </div>
    </form>
  )
}

const FIELD_SECTION: Record<string, string> = {
  site_title: 'general', contact_email: 'general', contact_phone: 'general', logo: 'general', favicon: 'general',
  call_for_papers_text: 'general', postal_address: 'general', site_description: 'general',
  reviewers_per_manuscript: 'review', review_days: 'review', revision_days: 'review', max_active_reviews: 'review',
  email_sender_name: 'email', analytics_id: 'integrations',
  facebook_url: 'general', twitter_url: 'general', instagram_url: 'general', linkedin_url: 'general',
}

type SectionProps = { d: Draft; set: <K extends keyof Draft>(k: K, v: Draft[K]) => void; errors: Record<string, string> }

function Card({ title, children, aside }: { title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="card stack" aria-label={title}>
      <div className="spread"><h2 style={{ fontSize: 17 }}>{title}</h2>{aside}</div>
      {children}
    </section>
  )
}

function Toggle({ label, hint, checked, onChange }: { label: string; hint?: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="check" style={{ alignItems: 'flex-start' }}>
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} style={{ marginTop: 2 }} />
      <span>{label}{hint && <><br /><span className="small muted" style={{ fontWeight: 400 }}>{hint}</span></>}</span>
    </label>
  )
}

export function ImageField({ label, current, file, onPick, hint }: {
  label: string; current: string | null; file: File | null | undefined; onPick: (f: File | null | undefined) => void; hint: string
}) {
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
  const src = file === null ? null : preview ?? current
  return (
    <div className="field">
      <span>{label}</span>
      <div className="row" style={{ gap: 12 }}>
        <div style={{ width: 64, height: 64, borderRadius: 10, border: '1px solid var(--border)', display: 'grid', placeItems: 'center', background: '#fff', overflow: 'hidden' }}>
          {src ? <img src={src} alt="" style={{ maxWidth: '100%', maxHeight: '100%' }} /> : <span className="small muted">None</span>}
        </div>
        <label className="btn btn--sm" style={{ cursor: 'pointer' }}>
          {src ? 'Replace' : 'Upload'}
          <input type="file" accept="image/png,image/jpeg,image/svg+xml,image/x-icon,image/webp" className="sr-only"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) onPick(f); e.target.value = '' }} />
        </label>
        {src && <button type="button" className="btn btn--sm btn--link" onClick={() => onPick(current ? null : undefined)}>Remove</button>}
      </div>
      <span className="field__hint">{hint}</span>
    </div>
  )
}

function General({ d, set, errors, data, files, setFiles }: SectionProps & {
  data: SiteSettingsResponse; files: Files; setFiles: (f: Files) => void
}) {
  const pick = (k: 'logo' | 'favicon') => (f: File | null | undefined) => {
    const next = { ...files }
    if (f === undefined) delete next[k]; else next[k] = f
    setFiles(next)
  }
  return (
    <>
      <Card title="Identity">
        <Input label="Site name" value={d.site_title} error={errors.site_title} onChange={(e) => set('site_title', e.target.value)} />
        <TextArea label="Short description" rows={2} value={d.site_description} hint="Shown in the site footer."
          onChange={(e) => set('site_description', e.target.value)} />
        <div className="grid-2">
          <ImageField label="Logo" current={data.settings.logo} file={files.logo} onPick={pick('logo')} hint="PNG or SVG, up to 2 MB." />
          <ImageField label="Favicon" current={data.settings.favicon} file={files.favicon} onPick={pick('favicon')} hint="Square, at least 32×32." />
        </div>
        {(errors.logo || errors.favicon) && <div className="alert alert--error">{errors.logo || errors.favicon}</div>}
      </Card>
      <Card title="Contact">
        <div className="grid-2">
          <Input label="Public email" type="email" value={d.contact_email} error={errors.contact_email} onChange={(e) => set('contact_email', e.target.value)} />
          <Input label="Phone" value={d.contact_phone} error={errors.contact_phone} onChange={(e) => set('contact_phone', e.target.value)} />
        </div>
        <TextArea label="Postal address" rows={3} value={d.postal_address} onChange={(e) => set('postal_address', e.target.value)} />
      </Card>
      <Card title="Footer">
        <Input label="Copyright line" value={d.footer_text} error={errors.footer_text} onChange={(e) => set('footer_text', e.target.value)} />
        <div className="grid-2">
          {([['facebook_url', 'Facebook'], ['twitter_url', 'X (Twitter)'], ['instagram_url', 'Instagram'], ['linkedin_url', 'LinkedIn']] as const).map(([k, label]) => (
            <Input key={k} label={`${label} page`} type="url" placeholder="https://" value={d[k]} error={errors[k]} onChange={(e) => set(k, e.target.value)} />
          ))}
        </div>
        <p className="small muted" style={{ margin: 0 }}>Empty ones aren’t shown. The description and contact details above also appear in the footer, and you can add links under <Link to="/console/pages">Site pages</Link>.</p>
      </Card>
      <Card title="Homepage">
        <Toggle label='Show "Call for papers" banner' hint="A strip across the top of every public page, with a link to submit."
          checked={d.show_call_for_papers} onChange={(v) => set('show_call_for_papers', v)} />
        {d.show_call_for_papers && <Input label="Banner text" maxLength={200} value={d.call_for_papers_text} error={errors.call_for_papers_text}
          onChange={(e) => set('call_for_papers_text', e.target.value)} />}
        <Toggle label="Maintenance mode" hint="Visitors see a “back soon” notice. Editors and admins can still sign in and work."
          checked={d.maintenance_mode} onChange={(v) => set('maintenance_mode', v)} />
        {d.maintenance_mode && <div className="alert alert--info">Once saved, the public site is closed to visitors until you turn this off.</div>}
      </Card>
      <HeroSlides />
      <Indexing journals={data.journals} />
    </>
  )
}

function NumberField({ label, value, onChange, error, hint, min = 1, max = 365, suffix }: {
  label: string; value: number; onChange: (n: number) => void; error?: string; hint?: string; min?: number; max?: number; suffix?: string
}) {
  return (
    <Input label={label} type="number" inputMode="numeric" min={min} max={max} value={Number.isNaN(value) ? '' : value} error={error}
      hint={hint ?? suffix} onChange={(e) => onChange(e.target.valueAsNumber)} />
  )
}

function Review({ d, set, errors }: SectionProps) {
  return (
    <>
      <Card title="Manuscript IDs">
        <fieldset style={{ border: 0, margin: 0, padding: 0 }} className="stack">
          <legend className="sr-only">ID format</legend>
          <label className="check"><input type="radio" name="idstyle" checked={d.manuscript_id_style === 'ms'} onChange={() => set('manuscript_id_style', 'ms')} />
            <span>Same prefix for every journal <span className="mono muted">MS-2026-0014</span></span></label>
          <label className="check"><input type="radio" name="idstyle" checked={d.manuscript_id_style === 'journal'} onChange={() => set('manuscript_id_style', 'journal')} />
            <span>Journal abbreviation <span className="mono muted">JJEL-2026-0014</span></span></label>
        </fieldset>
        <p className="small muted" style={{ margin: 0 }}>Applies to new submissions. Existing IDs don’t change.</p>
      </Card>
      <Card title="Review rules">
        <div className="grid-2">
          <NumberField label="Reviewers per manuscript" max={10} value={d.reviewers_per_manuscript} error={errors.reviewers_per_manuscript}
            hint="The dashboard flags manuscripts with fewer." onChange={(n) => set('reviewers_per_manuscript', n)} />
          <NumberField label="Active reviews per reviewer" max={50} value={d.max_active_reviews} error={errors.max_active_reviews}
            hint="Reviewers at this number show as “At capacity”." onChange={(n) => set('max_active_reviews', n)} />
          <NumberField label="Days to complete a review" value={d.review_days} error={errors.review_days}
            hint="Shown in invitations; later reviews count as overdue." onChange={(n) => set('review_days', n)} />
          <NumberField label="Days for revisions" value={d.revision_days} error={errors.revision_days}
            hint="Given to authors as a due date; flagged when passed." onChange={(n) => set('revision_days', n)} />
        </div>
        <Toggle label={`Require ${d.reviewers_per_manuscript || ''} completed review${d.reviewers_per_manuscript === 1 ? '' : 's'} before a decision`}
          hint="Blocks “accept” and “request revisions” until they’re in. Rejecting is always possible."
          checked={d.require_min_reviews} onChange={(v) => set('require_min_reviews', v)} />
        <Toggle label="Require the author to approve a proof before publishing"
          hint="Applies to articles that came from a submission. When off, only a proof you’ve sent and not had approved holds an issue back."
          checked={d.require_proof_approval} onChange={(v) => set('require_proof_approval', v)} />
      </Card>
      <Card title="Submissions">
        <div className="field">
          <span>Allowed file types</span>
          <div className="small">Word documents (.doc, .docx)</div>
          <span className="field__hint">Fixed: author details are removed from Word files automatically before reviewers download them.</span>
        </div>
        <Toggle label='Open "Become a reviewer" applications to the public'
          hint="When off, the form shows a closed notice and its links are hidden."
          checked={d.accept_reviewer_applications} onChange={(v) => set('accept_reviewer_applications', v)} />
      </Card>
    </>
  )
}

function Payments({ data }: { data: SiteSettingsResponse }) {
  const p = data.paystack
  return (
    <>
      <Card title="Paystack" aside={
        <span className={`pill pill--${p.connected ? (p.mode === 'live' ? 'green' : 'amber') : 'neutral'}`}>
          {p.connected ? `Connected · ${p.mode === 'live' ? 'Live' : 'Test'} mode` : 'Not set up'}
        </span>}>
        <dl className="grid-2" style={{ margin: 0 }}>
          <div><dt className="small muted">Public key</dt><dd className="mono" style={{ margin: 0 }}>{p.public_key || '—'}</dd></div>
          <div><dt className="small muted">Secret key</dt><dd style={{ margin: 0 }} className="small">Stored in the server’s environment settings, never in the database.</dd></div>
          <div style={{ gridColumn: '1 / -1' }}><dt className="small muted">Webhook URL</dt>
            <dd className="row" style={{ margin: 0 }}><span className="mono" style={{ wordBreak: 'break-all' }}>{p.webhook_url}</span><CopyButton text={p.webhook_url} /></dd></div>
        </dl>
        {!p.connected && <p className="small muted" style={{ margin: 0 }}>Set PAYSTACK_PUBLIC_KEY and PAYSTACK_SECRET_KEY in the server’s .env file, then restart the app.</p>}
      </Card>
      <Card title="Fees">
        <p className="small" style={{ margin: 0 }}>Set what each journal charges, and see every payment, under <Link to="/console/fees">Fees &amp; payments</Link>.</p>
      </Card>
    </>
  )
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  return (
    <button type="button" className="btn btn--sm" onClick={() => navigator.clipboard.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500) })}>
      {done ? 'Copied' : 'Copy'}
    </button>
  )
}

function Email({ d, set, errors, data }: SectionProps & { data: SiteSettingsResponse }) {
  const toast = useToast()
  const test = useMutation({
    mutationFn: () => post<{ sent_to: string }>('/settings/test-email/'),
    onSuccess: (r) => toast(`Test email sent to ${r.sent_to}`),
    onError: (e) => toast(e.message, 'error'),
  })
  const e = data.email
  return (
    <Card title="Email delivery" aside={<span className={`pill pill--${e.delivers ? 'green' : 'amber'}`}>{e.delivers ? 'Sending' : 'Not sending'}</span>}>
      <div className="grid-2">
        <Input label="Sender name" value={d.email_sender_name} error={errors.email_sender_name} placeholder={d.site_title}
          hint="Leave empty to use the site name." onChange={(ev) => set('email_sender_name', ev.target.value)} />
        <div className="field"><span>From address</span><div className="mono" style={{ padding: '10px 0' }}>{e.from_address}</div>
          <span className="field__hint">Set as DEFAULT_FROM_EMAIL in the server’s .env. It must be verified with your email provider.</span></div>
      </div>
      <div className="small">
        {e.delivers ? <>Provider: <strong>{e.host || 'SMTP'}</strong></> :
          <>Emails are printed to the server log instead of sent (<span className="mono">{e.backend}</span> backend). This is normal on a development computer.</>}
      </div>
      <div className="spread">
        <button type="button" className="btn btn--sm" disabled={test.isPending} onClick={() => test.mutate()}>{test.isPending ? 'Sending…' : 'Send test email'}</button>
        <Link to="/console/emails" className="btn btn--link">Edit email templates →</Link>
      </div>
    </Card>
  )
}

function Integration({ name, body, state }: { name: string; body: ReactNode; state: 'on' | 'off' }) {
  return (
    <div className="spread" style={{ padding: '14px 0', borderTop: '1px solid var(--divider)', alignItems: 'flex-start', flexWrap: 'nowrap', gap: 16 }}>
      <div><div style={{ fontWeight: 600 }}>{name}</div><div className="small muted">{body}</div></div>
      <span className={`pill pill--${state === 'on' ? 'green' : 'neutral'}`} style={{ whiteSpace: 'nowrap' }}>{state === 'on' ? 'On' : 'Not set up'}</span>
    </div>
  )
}

function Integrations({ d, set, errors, data }: SectionProps & { data: SiteSettingsResponse }) {
  const g = data.google
  return (
    <>
    <Card title="Sign in with Google" aside={<span className={`pill pill--${g.configured ? (d.google_sign_in ? 'green' : 'neutral') : 'neutral'}`}>{!g.configured ? 'Not set up' : d.google_sign_in ? 'On' : 'Off'}</span>}>
      <Toggle label="Let people sign in and register with Google" hint={g.configured ? 'Passwords keep working either way.' : 'Takes effect once the Google keys are on the server.'}
        checked={d.google_sign_in} onChange={(v) => set('google_sign_in', v)} />
      {!g.configured && <p className="small muted" style={{ margin: 0 }}>Create an OAuth client in the Google Cloud console, then put GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in the server’s .env file and restart the app.</p>}
      <div className="small"><span className="muted">Redirect address to give Google</span>
        <div className="row"><span className="mono" style={{ wordBreak: 'break-all' }}>{g.redirect_uri}</span><CopyButton text={g.redirect_uri} /></div></div>
    </Card>
    <Card title="Google Analytics" aside={<span className={`pill pill--${data.settings.analytics_id ? 'green' : 'neutral'}`}>{data.settings.analytics_id ? 'On' : 'Off'}</span>}>
      <Input label="Measurement ID" placeholder="G-AB12CD34EF" value={d.analytics_id} error={errors.analytics_id} onChange={(e) => set('analytics_id', e.target.value)}
        hint="Optional. Visitors are asked first, and it never runs on sign-in, submission or review pages. Leave empty to turn it off." />
    </Card>
    <Card title="Other integrations">
      <div>
        <Integration name="Built-in statistics" state="on"
          body={<>Counts article views and PDF downloads for the dashboard (bots excluded). {data.analytics.views_counted.toLocaleString()} views counted so far.</>} />
        <Integration name="Google Scholar" state="on" body="Citation tags on every published article page so Scholar can index it." />
        <Integration name="Crossref DOIs" state="off" body="Register a DOI for each article when its issue is published. Needs a Crossref membership and prefix." />
        <Integration name="ORCID" state="off" body="Let authors and reviewers sign in with ORCID and attach their iD automatically. Board members’ ORCID iDs can already be added by hand." />
        <Integration name="Similarity check" state="off" body="Upload reports from your plagiarism tool, or connect an API if the department has one." />
      </div>
    </Card>
    </>
  )
}

function Backups() {
  return (
    <>
      <Card title="Backups" aside={<span className="pill pill--neutral">Not set up</span>}>
        <p className="small" style={{ margin: 0 }}>
          Automatic backups aren’t run by the app yet. Until they are, use cPanel’s <strong>Backup</strong> tool to download the
          database and the <span className="mono">media</span> folder regularly.
        </p>
      </Card>
      <Card title="Export">
        <div className="row">
          <a className="btn" href="/api/v1/export/articles.csv" download>Export articles (CSV)</a>
          <button type="button" className="btn" disabled title="Needs Crossref set up">Export issue metadata (Crossref XML)</button>
        </div>
        <p className="small muted" style={{ margin: 0 }}>The CSV lists every article with its journal, issue, authors, DOI, and view and download counts. It opens in Excel.</p>
      </Card>
    </>
  )
}
