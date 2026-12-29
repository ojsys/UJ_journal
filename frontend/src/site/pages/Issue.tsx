import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { formatLongDate, pub, useTitle } from '../hooks'
import { ArticleItem, PageState } from '../parts'
import type { ArticleCard, IssueCard, JournalNav } from '../types'

type Neighbour = { id: number; label: string } | null

export default function IssuePage() {
  const { slug = '', id = '' } = useParams()
  const { data, isLoading, error } = useQuery({
    queryKey: ['public', 'issue', slug, id],
    queryFn: () => pub<{ journal: JournalNav; issue: IssueCard & { description_html: string }; articles: ArticleCard[]; newer: Neighbour; older: Neighbour }>(`journals/${slug}/issues/${id}/`),
  })
  useTitle(data && `${data.issue.label} · ${data.journal.short_name}`)
  if (!data) return <PageState isLoading={isLoading} error={error} />
  const { issue, articles } = data
  return (
    <div className="wrap section layout-2">
      <div className="stack">
        <nav className="crumbs" aria-label="Breadcrumb"><Link to={`/journals/${slug}/issues`}>All issues</Link><span aria-hidden>›</span><span>{issue.label}</span></nav>
        <div>
          <h2 style={{ fontSize: 26 }}>{issue.label}</h2>
          {issue.title && <p style={{ fontSize: 18, marginTop: 4 }}>{issue.title}</p>}
          {issue.published_date && <p className="small muted" style={{ marginTop: 4 }}>Published {formatLongDate(issue.published_date)}</p>}
        </div>
        {issue.description_html && <div className="prose" dangerouslySetInnerHTML={{ __html: issue.description_html }} />}
        <section className="card">
          <h3 style={{ marginBottom: 12 }}>Table of contents</h3>
          <div className="alist">
            {articles.map((a) => <ArticleItem key={a.id} a={{ ...a, issue: null, published_at: null }} showJournal={false} showAbstract={false} />)}
            {articles.length === 0 && <p className="muted">No articles in this issue yet.</p>}
          </div>
        </section>
        {(data.older || data.newer) && (
          <nav className="spread" aria-label="Other issues">
            {data.older ? <Link to={`/journals/${slug}/issues/${data.older.id}`}>← Older: {data.older.label}</Link> : <span />}
            {data.newer && <Link to={`/journals/${slug}/issues/${data.newer.id}`}>Newer: {data.newer.label} →</Link>}
          </nav>
        )}
      </div>
      <aside className="stack">
        {issue.cover && <img src={issue.cover} alt={`Cover of ${issue.label}`} style={{ width: '100%', borderRadius: 12, border: '1px solid var(--border)' }} />}
        <section className="side-card">
          <h2>This issue</h2>
          <dl className="kv">
            <dt>Volume</dt><dd>{issue.volume}</dd>
            {issue.number && <><dt>Number</dt><dd>{issue.number}</dd></>}
            <dt>Year</dt><dd>{issue.year}</dd>
            <dt>Articles</dt><dd>{articles.length}</dd>
          </dl>
          {issue.pdf && <a className="btn btn--primary btn--sm" href={issue.pdf}>Download full issue (PDF)</a>}
        </section>
      </aside>
    </div>
  )
}
