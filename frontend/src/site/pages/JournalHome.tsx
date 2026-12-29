import { Link, useParams } from 'react-router'
import { useTitle } from '../hooks'
import { ArticleItem, IndexingStrip, IssueCardLink, MostRead, StatsStrip } from '../parts'
import { useJournal } from './JournalLayout'

export default function JournalHomePage() {
  const { slug = '' } = useParams()
  const { data: j } = useJournal(slug)
  useTitle(j?.name)
  if (!j) return null
  const latest = j.latest_issue
  return (
    <>
    <div className="wrap"><StatsStrip s={j.stats} /></div>
    <div className="wrap section layout-2">
      <div className="stack" style={{ gap: 32 }}>
        {(j.about || j.description_html) && (
          <section className="card">
            <h2 style={{ fontSize: 20, marginBottom: 12 }}>About the journal</h2>
            <div className="prose" dangerouslySetInnerHTML={{ __html: j.about || j.description_html }} />
          </section>
        )}

        {latest && (
          <section className="card stack" style={{ gap: 12 }}>
            <div className="section__head" style={{ margin: 0 }}>
              <div><span className="eyebrow">Latest issue</span><h2 style={{ fontSize: 20 }}>{latest.label}</h2></div>
              <Link to={`/journals/${slug}/issues/${latest.id}`} className="btn btn--sm">Table of contents</Link>
            </div>
            {latest.title && <strong>{latest.title}</strong>}
            {latest.description && <p className="small muted">{latest.description}</p>}
            {latest.pdf && <a className="small" href={latest.pdf}>Download the full issue (PDF)</a>}
          </section>
        )}

        {j.recent_issues.length > 1 && (
          <section>
            <div className="section__head"><h2>Recent issues</h2><Link className="small" to={`/journals/${slug}/issues`}>All issues →</Link></div>
            <div className="icards icards--row">{j.recent_issues.slice(0, 3).map((i) => <IssueCardLink key={i.id} i={i} />)}</div>
          </section>
        )}

        <section>
          <div className="section__head"><h2>Recent articles</h2><Link className="small" to={`/articles/search?journal=${slug}`}>All {j.short_name} articles →</Link></div>
          <div className="card"><div className="alist">
            {j.recent_articles.map((a) => <ArticleItem key={a.id} a={a} showJournal={false} />)}
            {j.recent_articles.length === 0 && <p className="muted">Nothing published yet.</p>}
          </div></div>
        </section>

        {j.guidelines.length > 0 && (
          <section className="card stack">
            <h2 style={{ fontSize: 20 }}>Guidelines for authors</h2>
            {j.guidelines.map((g) => (
              <details key={g.title}><summary style={{ fontWeight: 600, cursor: 'pointer' }}>{g.title}</summary>
                <div className="prose" style={{ marginTop: 8 }} dangerouslySetInnerHTML={{ __html: g.content }} /></details>
            ))}
          </section>
        )}
      </div>

      <aside className="stack">
        <section className="side-card">
          <h2>Submit to {j.short_name}</h2>
          <p className="small">Manuscripts are double-blind peer reviewed. You’ll need an account to submit and follow your manuscript.</p>
          {j.checklist.length > 0 && (
            <>
              <span className="small" style={{ fontWeight: 600 }}>Before you submit, check that:</span>
              <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>{j.checklist.map((c) => <li key={c.text}>{c.text}</li>)}</ul>
            </>
          )}
          <a className="btn btn--primary btn--sm" href={`/journals/${slug}/submit/`}>Submit a paper</a>
        </section>

        {j.lead_editors.length > 0 && (
          <section className="side-card">
            <h2>Editors</h2>
            {j.lead_editors.map((m) => (
              <div key={m.name} className="person">
                {m.photo ? <img className="person__photo" src={m.photo} alt="" style={{ width: 40, height: 40 }} />
                  : <span className="person__photo" style={{ width: 40, height: 40, fontSize: 13 }}>{m.initials}</span>}
                <div className="small"><strong>{m.name}</strong><div className="muted">{m.position}</div></div>
              </div>
            ))}
            <Link className="small" to={`/journals/${slug}/editorial-board`}>Full editorial board →</Link>
          </section>
        )}

        <MostRead articles={j.most_read} />

        {j.top_authors.length > 0 && (
          <section className="side-card">
            <h2>Frequent authors</h2>
            {j.top_authors.map((p) => (
              <div key={p.slug} className="small">
                <Link to={`/authors/${p.slug}`} style={{ fontWeight: 600 }}>{p.name}</Link> · {p.articles} articles
                {p.affiliation && <div className="muted">{p.affiliation}</div>}
              </div>
            ))}
          </section>
        )}

        <section className="side-card">
          <h2>Journal details</h2>
          <dl className="kv">
            {j.issn_print && <><dt>ISSN (print)</dt><dd>{j.issn_print}</dd></>}
            {j.issn_online && <><dt>ISSN (online)</dt><dd>{j.issn_online}</dd></>}
            {j.published_by && <><dt>Publisher</dt><dd>{j.published_by}</dd></>}
            <dt>Issues</dt><dd>{j.issue_count}</dd>
            {j.contact_email && <><dt>Contact</dt><dd><a href={`mailto:${j.contact_email}`}>{j.contact_email}</a></dd></>}
          </dl>
        </section>
      </aside>
    </div>
    <IndexingStrip services={j.indexing} />
    </>
  )
}
