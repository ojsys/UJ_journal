import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { pub, useSite, useTitle } from '../hooks'
import type { JournalTag } from '../types'

export default function ContactPage() {
  useTitle('Contact us')
  const { data: s } = useSite()
  const { data: journals } = useQuery({ queryKey: ['public', 'contact'], queryFn: () => pub<(JournalTag & { contact_email: string; published_by: string })[]>('contact/') })
  const offices = journals?.filter((j) => j.contact_email) ?? []
  return (
    <div className="wrap section stack" style={{ maxWidth: 820, gap: 24 }}>
      <div><h1>Contact us</h1><p className="muted" style={{ marginTop: 8 }}>For anything about one journal, write to its editorial office. They’ll need your manuscript ID if you have one.</p></div>
      {offices.length > 0 && (
        <section className="card stack">
          <h2 style={{ fontSize: 18 }}>Editorial offices</h2>
          {offices.map((j) => (
            <div key={j.slug} className="spread" style={{ borderTop: '1px solid var(--divider)', paddingTop: 12 }}>
              <div><strong>{j.name}</strong>{j.published_by && <div className="small muted">{j.published_by}</div>}</div>
              <a href={`mailto:${j.contact_email}`}>{j.contact_email}</a>
            </div>
          ))}
        </section>
      )}
      <section className="card stack">
        <h2 style={{ fontSize: 18 }}>Everything else</h2>
        <address className="stack" style={{ fontStyle: 'normal', gap: 6 }}>
          {s?.contact_email && <a href={`mailto:${s.contact_email}`}>{s.contact_email}</a>}
          {s?.contact_phone && <a href={`tel:${s.contact_phone.replace(/\s/g, '')}`}>{s.contact_phone}</a>}
          {s?.postal_address && <span style={{ whiteSpace: 'pre-line' }}>{s.postal_address}</span>}
        </address>
      </section>
      <section className="card stack">
        <h2 style={{ fontSize: 18 }}>You may not need to write</h2>
        <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 6 }}>
          <li><Link to="/submissions/">Track your submission</Link>, or message its editors from there</li>
          <li><Link to="/password-reset/">Reset your password</Link></li>
          <li><Link to="/verify-certificate">Verify a reviewer certificate</Link></li>
          <li><Link to="/for-editors">Help for editors</Link></li>
        </ul>
      </section>
    </div>
  )
}
