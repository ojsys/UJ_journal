import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { pub, useTitle } from '../hooks'
import { PageState } from '../parts'
import type { JournalNav } from '../types'

export default function FeesPage() {
  const { slug = '' } = useParams()
  const { data: d, isLoading, error } = useQuery({
    queryKey: ['public', 'fees', slug],
    queryFn: () => pub<{ journal: JournalNav; fee: string | null; submission_fee: string | null; note: string; contact_email: string }>(`journals/${slug}/fees/`),
  })
  useTitle(d && `Fees · ${d.journal.short_name}`)
  if (!d) return <PageState isLoading={isLoading} error={error} />
  return (
    <div className="wrap section stack" style={{ maxWidth: 820, gap: 20 }}>
      <h2 style={{ fontSize: 26 }}>Fees</h2>
      {d.fee || d.submission_fee ? (
        <>
          <div className="card card--flush"><div className="table-wrap">
            <table className="table">
              <thead><tr><th scope="col">Charge</th><th scope="col">Amount</th><th scope="col">When it’s due</th></tr></thead>
              <tbody>
                {d.submission_fee && <tr><td style={{ fontWeight: 600 }}>Processing fee</td><td>{d.submission_fee}</td><td>When you submit, before the editors start on your manuscript</td></tr>}
                {d.fee && <tr><td style={{ fontWeight: 600 }}>Publication fee</td><td>{d.fee}</td><td>After your manuscript is accepted, before it’s published</td></tr>}
              </tbody>
            </table>
          </div></div>
          <p>{!d.submission_fee && 'Submitting is free. '}{d.fee ? 'The publication fee isn’t due if your manuscript isn’t accepted. ' : 'There is no charge on acceptance. '}You pay online from the manuscript’s page in your <Link to="/submissions/">submissions</Link>.</p>
        </>
      ) : (
        <div className="card">{d.journal.name} doesn’t currently charge authors a fee.</div>
      )}
      {d.note && <p style={{ whiteSpace: 'pre-line' }}>{d.note}</p>}
      {d.contact_email && <p className="small muted">Questions about fees or waivers? Write to <a href={`mailto:${d.contact_email}`}>{d.contact_email}</a>.</p>}
    </div>
  )
}
