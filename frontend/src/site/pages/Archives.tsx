import { useEffect, useRef, useSyncExternalStore, type RefObject } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { formatLongDate, pub, useSite, useTitle } from '../hooks'
import { ArticleItem, PageState } from '../parts'
import type { ArticleCard, IssueCard } from '../types'

const wideQuery = window.matchMedia('(min-width: 901px)')
/** Wide: list and articles side by side. Narrow: articles open under the issue. */
const useWide = () => useSyncExternalStore(
  (cb) => { wideQuery.addEventListener('change', cb); return () => wideQuery.removeEventListener('change', cb) },
  () => wideQuery.matches)

const countLabel = (n: number | null) => `${n ?? 0} article${n === 1 ? '' : 's'}`

function IssueArticles({ issue, header }: { issue: IssueCard; header: boolean }) {
  const { slug } = issue.journal
  const { data, isLoading, error } = useQuery({
    queryKey: ['public', 'issue', slug, String(issue.id)],
    queryFn: () => pub<{ articles: ArticleCard[] }>(`journals/${slug}/issues/${issue.id}/`),
  })
  return (
    <>
      <header className="arch__head">
        {header && (
          <>
            {issue.cover && <img src={issue.cover} alt={`Cover of ${issue.label}`} />}
            <div className="arch__title">
              <Link to={`/journals/${slug}`} className="small" style={{ color: issue.journal.color, fontWeight: 600 }}>{issue.journal.name}</Link>
              <h2>{issue.label}</h2>
              {issue.title && <p>{issue.title}</p>}
              {issue.description && <p className="small">{issue.description}</p>}
              <p className="small muted">{countLabel(issue.article_count)}{issue.published_date && ` · Published ${formatLongDate(issue.published_date)}`}</p>
            </div>
          </>
        )}
        <div className="arch__actions">
          {issue.pdf && <a className="btn btn--primary btn--sm" href={issue.pdf}>Download full issue (PDF)</a>}
          <Link className="btn btn--sm" to={`/journals/${slug}/issues/${issue.id}`}>Issue page</Link>
        </div>
      </header>
      {!data ? <PageState isLoading={isLoading} error={error} /> : (
        <div className="alist">
          {data.articles.map((a) => <ArticleItem key={a.id} a={{ ...a, issue: null, published_at: null }} showJournal={false} showAbstract={false} />)}
          {data.articles.length === 0 && <p className="muted">No articles in this issue yet.</p>}
        </div>
      )}
    </>
  )
}

export default function ArchivesPage() {
  useTitle('Archives')
  const wide = useWide()
  const { data: site } = useSite()
  const [params, setParams] = useSearchParams()
  const journal = params.get('journal') ?? ''
  const { data, isLoading, error } = useQuery({
    queryKey: ['public', 'archives', journal], queryFn: () => pub<IssueCard[]>(`archives/${journal ? `?journal=${journal}` : ''}`),
  })
  const years = [...new Set(data?.map((i) => i.year))]
  const picked = data?.find((i) => String(i.id) === params.get('issue'))
  const open = picked ?? (wide ? data?.[0] : undefined)

  // After a click, bring the start of the chosen issue into view if it would be off screen.
  // Decided before the switch: while articles load the page is briefly shorter, so positions mislead.
  const target = useRef<HTMLElement>(null)
  const scroll = useRef(false)
  useEffect(() => {
    if (scroll.current) target.current?.scrollIntoView({ block: 'start', behavior: 'instant' })
    scroll.current = false
  }, [open?.id])

  const go = (issue: IssueCard | null) => {
    // Narrow: closing a long issue above moves everything, so always re-align.
    scroll.current = issue !== null && (wide ? (target.current?.getBoundingClientRect().top ?? 0) < 0 : open !== undefined)
    const next: Record<string, string> = {}
    if (journal) next.journal = journal
    if (issue) next.issue = String(issue.id)
    setParams(next, { preventScrollReset: true })
  }

  return (
    <div className="wrap section stack" style={{ gap: 24 }}>
      <div className="spread">
        <div><h1>Archives</h1><p className="muted" style={{ marginTop: 6 }}>Choose an issue to see its articles.</p></div>
        {(site?.journals.length ?? 0) > 1 && (
          <label className="row small" style={{ gap: 6 }}>Journal
            <select className="select" style={{ width: 'auto' }} value={journal} onChange={(e) => setParams(e.target.value ? { journal: e.target.value } : {})}>
              <option value="">All journals</option>
              {site?.journals.map((j) => <option key={j.slug} value={j.slug}>{j.short_name}</option>)}
            </select></label>
        )}
      </div>
      {!data ? <PageState isLoading={isLoading} error={error} />
        : data.length === 0 ? <p className="card muted">No issues published yet.</p> : (
          <div className="arch">
            <nav className="arch__list" aria-label="Issues">
              {years.map((y) => (
                <section key={y}>
                  <h2 className="eyebrow">{y}</h2>
                  <ul>
                    {data.filter((i) => i.year === y).map((i) => {
                      const on = i.id === open?.id
                      return (
                        <li key={i.id} ref={on && !wide ? target as RefObject<HTMLLIElement> : undefined}>
                          <button type="button" className="arch__item" onClick={() => go(on && !wide ? null : i)}
                            {...(wide ? { 'aria-current': on } : { 'aria-expanded': on })}>
                            {i.cover ? <img src={i.cover} alt="" loading="lazy" /> : <span className="arch__nocover" style={{ background: i.journal.color }} />}
                            <span className="arch__label">
                              {!journal && <span className="small" style={{ color: i.journal.color, fontWeight: 600 }}>{i.journal.short_name}</span>}
                              <strong>{i.label}</strong>
                              {i.title && <span className="small">{i.title}</span>}
                              <span className="small muted">{countLabel(i.article_count)}</span>
                            </span>
                            <span className="arch__chev" aria-hidden />
                          </button>
                          {on && !wide && <div className="arch__inline"><IssueArticles issue={i} header={false} /></div>}
                        </li>
                      )
                    })}
                  </ul>
                </section>
              ))}
            </nav>
            {wide && open && (
              <section className="card arch__panel" aria-label={`Articles in ${open.label}`} ref={target}>
                <IssueArticles key={open.id} issue={open} header />
              </section>
            )}
          </div>
        )}
    </div>
  )
}
