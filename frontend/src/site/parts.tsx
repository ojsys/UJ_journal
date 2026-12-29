import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { ErrorNote, Skeleton } from '../components/ui'
import { formatLongDate, isNotFound } from './hooks'
import NotFound from './pages/NotFound'
import type { ArticleCard, IndexingService, IssueCard, JournalCard, Stats } from './types'

const BYLINE_MAX = 6

function Byline({ people }: { people: ArticleCard['bylines'] }) {
  if (people.length === 0) return null
  const shown = people.length > BYLINE_MAX ? people.slice(0, BYLINE_MAX - 1) : people
  const more = people.length - shown.length
  return (
    <p className="aitem__by"><span className="sr-only">By </span>
      {shown.map((p, i) => (
        <span key={i}>{i > 0 && ', '}{p.slug ? <Link to={`/authors/${p.slug}`}>{p.name}</Link> : p.name}</span>
      ))}
      {more > 0 && ` and ${more} more`}
    </p>
  )
}

export function ArticleItem({ a, showJournal = true, showAbstract = true }: { a: ArticleCard; showJournal?: boolean; showAbstract?: boolean }) {
  const j = a.journal
  const facts: [string, ReactNode][] = []
  if (showJournal && j) {
    facts.push(['Journal', (
      <Link to={`/journals/${j.slug}`} style={{ color: j.color, fontWeight: 600 }}>
        <span className="aitem__long">{j.name}</span><span className="aitem__short">{j.short_name}</span>
      </Link>
    )])
  }
  if (a.issue) facts.push(['Issue', j && a.issue.is_published ? <Link to={`/journals/${j.slug}/issues/${a.issue.id}`}>{a.issue.label}</Link> : a.issue.label])
  if (a.pages) facts.push(['Pages', a.pages.replace('-', '–')])
  if (a.published_at) facts.push(['Published', formatLongDate(a.published_at)])
  return (
    <article className="aitem">
      <div className="aitem__head">
        <h3 className="aitem__title"><Link to={`/articles/${a.id}`}>{a.title}</Link></h3>
        <Byline people={a.bylines} />
      </div>
      {facts.length > 0 && <dl className="aitem__facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
      {((showAbstract && a.abstract) || a.has_pdf) && (
        <div className="aitem__body">
          {showAbstract && a.abstract && <p className="aitem__abs">{a.abstract}</p>}
          {a.has_pdf && <a className="aitem__pdf" href={`/articles/${a.id}/pdf/`}>Download PDF<span className="sr-only">: {a.title}</span></a>}
        </div>
      )}
    </article>
  )
}

export function JournalCardLink({ j }: { j: JournalCard }) {
  return (
    <Link className="jcard" to={`/journals/${j.slug}`}>
      <span className="jcard__band" style={{ background: j.color }} />
      <span className="jcard__body">
        <span className="jcard__abbr" style={{ color: j.color }}>{j.short_name}</span>
        <h3>{j.name}</h3>
        {j.tagline && <span className="small" style={{ fontWeight: 500 }}>{j.tagline}</span>}
        {j.description && <span className="small muted">{j.description}</span>}
      </span>
      <span className="jcard__foot">
        <span>{j.issue_count ?? 0} issue{j.issue_count === 1 ? '' : 's'}</span>
        <span>{j.article_count ?? 0} article{j.article_count === 1 ? '' : 's'}</span>
        {j.issn_online && <span>e-ISSN {j.issn_online}</span>}
      </span>
    </Link>
  )
}

export function IssueCardLink({ i, showJournal = false }: { i: IssueCard; showJournal?: boolean }) {
  return (
    <Link className="icard" to={`/journals/${i.journal.slug}/issues/${i.id}`}>
      {i.cover && <img className="icard__cover" src={i.cover} alt="" loading="lazy" />}
      {showJournal && <span className="small" style={{ color: i.journal.color, fontWeight: 600 }}>{i.journal.short_name}</span>}
      <strong>{i.label}</strong>
      {i.title && <span className="small">{i.title}</span>}
      <span className="small muted">{i.article_count ?? 0} article{i.article_count === 1 ? '' : 's'}{i.published_date && ` · ${formatLongDate(i.published_date)}`}</span>
    </Link>
  )
}

export function StatsStrip({ s }: { s: Stats }) {
  // Zeros on a new journal say nothing useful.
  const rows = ([['Articles', s.articles], ['Authors', s.authors], ['Article views', s.views], ['Downloads', s.downloads]] as const).filter(([, n]) => n > 0)
  if (rows.length < 2) return null
  return <dl className="stats">{rows.map(([k, n]) => <div key={k}><dt>{k}</dt><dd>{n.toLocaleString()}</dd></div>)}</dl>
}

export function MostRead({ articles, showJournal = false }: { articles: ArticleCard[]; showJournal?: boolean }) {
  if (articles.length === 0) return null
  return (
    <section className="side-card">
      <h2>Most read</h2>
      <ol className="ranked">
        {articles.map((a) => (
          <li key={a.id}><Link to={`/articles/${a.id}`}>{a.title}</Link>
            <span className="small muted">{showJournal && a.journal && `${a.journal.short_name} · `}{a.views!.toLocaleString()} view{a.views === 1 ? '' : 's'}</span></li>
        ))}
      </ol>
    </section>
  )
}

export function IndexingStrip({ services }: { services: IndexingService[] }) {
  if (services.length === 0) return null
  return (
    <section className="wrap section">
      <h2 style={{ fontSize: 18, marginBottom: 12 }}>Indexing and memberships</h2>
      <ul className="indexing">
        {services.map((s) => {
          const face = s.logo ? <img src={s.logo} alt={s.name} loading="lazy" /> : <span>{s.name}</span>
          return <li key={s.name}>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{face}</a> : face}</li>
        })}
      </ul>
    </section>
  )
}

/** Loading / not-found / error states for a page's main query. */
export function PageState({ isLoading, error }: { isLoading: boolean; error: unknown }) {
  if (isNotFound(error)) return <NotFound />
  if (error) return <div className="wrap section"><ErrorNote error={error} /></div>
  if (isLoading) return <div className="wrap section"><div className="card"><Skeleton lines={6} /></div></div>
  return null
}
