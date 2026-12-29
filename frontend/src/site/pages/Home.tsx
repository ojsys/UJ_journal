import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { pub, useSite, useTitle } from '../hooks'
import { ArticleItem, IndexingStrip, IssueCardLink, JournalCardLink, MostRead, PageState, StatsStrip } from '../parts'
import type { HomeData } from '../types'

export default function HomePage() {
  useTitle(undefined)
  const { data: site } = useSite()
  const { data, isLoading, error } = useQuery({ queryKey: ['public', 'home'], queryFn: () => pub<HomeData>('home/') })
  if (!data) return <PageState isLoading={isLoading} error={error} />
  const slide = data.slides[0]
  return (
    <>
      <section className="hero" style={slide?.image ? { backgroundImage: `url(${slide.image})` } : undefined}>
        <div className="wrap">
          <span className="eyebrow" style={{ color: '#D6D0C5' }}>University of Jos · Open access</span>
          <h1 style={{ marginTop: 10 }}>{slide?.title || site?.site_title || 'Jos eJournals'}</h1>
          <p>{slide?.subtitle || site?.site_description || 'Peer-reviewed research from the University of Jos, free to read.'}</p>
          <div className="row">
            {slide?.button_url
              ? <a className="btn btn--light" href={slide.button_url}>{slide.button_text || 'Learn more'}</a>
              : <Link className="btn btn--light" to="/journals">Browse the journals</Link>}
            <a className="btn btn--ghost-light" href="/submissions/new/">Submit a manuscript</a>
          </div>
        </div>
      </section>

      <div className="wrap"><StatsStrip s={data.stats} /></div>

      <section className="wrap section">
        <div className="section__head"><h2>Our journals</h2><Link to="/journals" className="small">All journals →</Link></div>
        <div className="journal-cards">{data.journals.map((j) => <JournalCardLink key={j.slug} j={j} />)}</div>
      </section>

      <div className="wrap section layout-2">
        <section>
          <div className="section__head"><h2>Latest articles</h2><Link to="/articles/search" className="small">Search all →</Link></div>
          <div className="card">
            <div className="alist">
              {data.latest_articles.map((a) => <ArticleItem key={a.id} a={a} />)}
              {data.latest_articles.length === 0 && <p className="muted">No articles have been published yet.</p>}
            </div>
          </div>
        </section>
        <aside className="stack">
          {data.featured_issues.length > 0 && (
            <section className="stack" style={{ gap: 12 }}>
              <h2 style={{ fontSize: 18 }}>Featured issues</h2>
              {data.featured_issues.map((i) => <IssueCardLink key={i.id} i={i} showJournal />)}
            </section>
          )}
          <MostRead articles={data.most_read} showJournal />
          <section className="side-card">
            <h2>Publish with us</h2>
            <p className="small">Every manuscript is double-blind peer reviewed by specialists. Accepted articles are free to read online.</p>
            <a className="btn btn--primary btn--sm" href="/submissions/new/">Submit a manuscript</a>
            {site?.accept_reviewer_applications && <a className="small" href="/reviewers/apply/">Volunteer as a peer reviewer →</a>}
          </section>
        </aside>
      </div>
      <IndexingStrip services={data.indexing} />
    </>
  )
}
