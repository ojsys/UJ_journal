import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { formatLongDate, pub, useSite, useTitle } from '../hooks'
import { PageState } from '../parts'

/** About us, Privacy and any other page written in the console under Site pages. */
export default function SitePageView({ slug: fixed }: { slug?: string }) {
  const { page = '' } = useParams()
  const slug = fixed ?? page
  const { data: site } = useSite()
  const { data: p, isLoading, error } = useQuery({
    queryKey: ['public', 'site-page', slug],
    queryFn: () => pub<{ title: string; content: string; updated_at: string }>(`pages/${slug}/`),
  })
  useTitle(p?.title)
  if (!p) return <PageState isLoading={isLoading} error={error} />
  const about = slug === 'about'
  return (
    <div className="wrap section stack" style={{ maxWidth: 820, gap: 28 }}>
      <article className="stack" style={{ gap: 16 }}>
        <h1>{p.title}</h1>
        {!about && <p className="small muted">Last updated {formatLongDate(p.updated_at)}</p>}
        <div className="prose" dangerouslySetInnerHTML={{ __html: p.content }} />
      </article>
      {about && site && (
        <>
          <section className="stack" style={{ gap: 12 }}>
            <h2 style={{ fontSize: 22 }}>Our journals</h2>
            <div className="card card--flush">
              {site.journals.map((j, i) => (
                <div key={j.slug} style={{ padding: '16px 20px', borderTop: i ? '1px solid var(--divider)' : undefined }}>
                  <Link to={`/journals/${j.slug}`} style={{ fontWeight: 600 }}>{j.name}</Link>
                  {j.tagline && <p className="small muted" style={{ marginTop: 2 }}>{j.tagline}</p>}
                  <p className="small row" style={{ gap: 14, marginTop: 6 }}>
                    <Link to={`/journals/${j.slug}/editorial-board`}>Editorial board</Link>
                    <Link to={`/journals/${j.slug}/issues`}>Issues</Link>
                    <Link to={`/journals/${j.slug}/fees`}>Fees</Link>
                  </p>
                </div>
              ))}
            </div>
          </section>
          <div className="row"><Link className="btn btn--primary" to="/submissions/new/">Submit a manuscript</Link><Link className="btn" to="/contact">Contact us</Link></div>
        </>
      )}
    </div>
  )
}
