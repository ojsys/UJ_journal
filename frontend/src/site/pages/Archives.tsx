import { useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { pub, useSite, useTitle } from '../hooks'
import { IssueCardLink, PageState } from '../parts'
import type { IssueCard } from '../types'

export default function ArchivesPage() {
  useTitle('Archives')
  const { data: site } = useSite()
  const [params, setParams] = useSearchParams()
  const journal = params.get('journal') ?? ''
  const { data, isLoading, error } = useQuery({
    queryKey: ['public', 'archives', journal], queryFn: () => pub<IssueCard[]>(`archives/${journal ? `?journal=${journal}` : ''}`),
  })
  const years = [...new Set(data?.map((i) => i.year))]
  return (
    <div className="wrap section stack" style={{ gap: 24 }}>
      <div className="spread">
        <div><h1>Archives</h1><p className="muted" style={{ marginTop: 6 }}>Every published issue, newest first.</p></div>
        <label className="row small" style={{ gap: 6 }}>Journal
          <select className="select" style={{ width: 'auto' }} value={journal} onChange={(e) => setParams(e.target.value ? { journal: e.target.value } : {})}>
            <option value="">All journals</option>
            {site?.journals.map((j) => <option key={j.slug} value={j.slug}>{j.short_name}</option>)}
          </select></label>
      </div>
      {!data ? <PageState isLoading={isLoading} error={error} /> : (
        <>
          {data.length === 0 && <p className="muted">No issues published yet.</p>}
          {years.map((y) => (
            <section key={y} className="stack" style={{ gap: 12 }}>
              <h2 className="eyebrow">{y}</h2>
              <div className="icards">{data.filter((i) => i.year === y).map((i) => <IssueCardLink key={i.id} i={i} showJournal={!journal} />)}</div>
            </section>
          ))}
        </>
      )}
    </div>
  )
}
