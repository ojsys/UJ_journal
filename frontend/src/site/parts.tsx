import { Link } from 'react-router'
import { ErrorNote, Skeleton } from '../components/ui'
import { formatLongDate, isNotFound } from './hooks'
import NotFound from './pages/NotFound'
import type { ArticleCard, IssueCard, JournalCard } from './types'

export function ArticleItem({ a, showJournal = true, showAbstract = true }: { a: ArticleCard; showJournal?: boolean; showAbstract?: boolean }) {
  return (
    <article className="aitem">
      <Link className="aitem__title" to={`/articles/${a.id}`}>{a.title}</Link>
      <div className="aitem__meta">
        <span>{a.authors.join(', ')}</span>
        {showJournal && a.journal && <span style={{ color: a.journal.color, fontWeight: 600 }}>{a.journal.short_name}</span>}
        {a.issue && <span>{a.issue.label}</span>}
        {a.pages && <span>pp. {a.pages}</span>}
        {a.published_at && <span>{formatLongDate(a.published_at)}</span>}
      </div>
      {showAbstract && a.abstract && <p className="aitem__abs">{a.abstract}</p>}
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

/** Loading / not-found / error states for a page's main query. */
export function PageState({ isLoading, error }: { isLoading: boolean; error: unknown }) {
  if (isNotFound(error)) return <NotFound />
  if (error) return <div className="wrap section"><ErrorNote error={error} /></div>
  if (isLoading) return <div className="wrap section"><div className="card"><Skeleton lines={6} /></div></div>
  return null
}
