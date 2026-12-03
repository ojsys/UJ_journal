import { useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { pub, useTitle } from '../hooks'
import { IssueCardLink, PageState } from '../parts'
import type { IssueCard, JournalNav } from '../types'

export default function IssuesPage() {
  const { slug = '' } = useParams()
  const { data, isLoading, error } = useQuery({
    queryKey: ['public', 'issues', slug],
    queryFn: () => pub<{ journal: JournalNav; years: { year: number; issues: IssueCard[] }[] }>(`journals/${slug}/issues/`),
  })
  useTitle(data && `Issues · ${data.journal.short_name}`)
  if (!data) return <PageState isLoading={isLoading} error={error} />
  return (
    <div className="wrap section stack" style={{ gap: 28 }}>
      <h2 style={{ fontSize: 24 }}>All issues</h2>
      {data.years.length === 0 && <p className="muted">No issues have been published yet.</p>}
      {data.years.map((y) => (
        <section key={y.year} className="stack" style={{ gap: 12 }}>
          <h3 className="eyebrow">{y.year}</h3>
          <div className="icards">{y.issues.map((i) => <IssueCardLink key={i.id} i={i} />)}</div>
        </section>
      ))}
    </div>
  )
}
