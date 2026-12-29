import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { useToast } from '../../components/ui'
import { formatLongDate, pub, useTitle } from '../hooks'
import { ArticleItem, PageState } from '../parts'
import type { ArticleData } from '../types'

export default function ArticlePage() {
  const { id = '' } = useParams()
  const { data: a, isLoading, error } = useQuery({
    queryKey: ['public', 'article', id], queryFn: () => pub<ArticleData>(`articles/${id}/`),
  })
  useTitle(a?.title)
  if (!a) return <PageState isLoading={isLoading} error={error} />
  const j = a.journal_full
  return (
    <>
      {j && <div style={{ background: j.color, height: 6 }} />}
      <div className="wrap section layout-2">
        <article className="stack" style={{ gap: 20 }}>
          <nav className="crumbs" aria-label="Breadcrumb">
            {j && <><Link to={`/journals/${j.slug}`}>{j.name}</Link><span aria-hidden>›</span></>}
            {j && a.issue && <><Link to={`/journals/${j.slug}/issues/${a.issue.id}`}>{a.issue.label}</Link><span aria-hidden>›</span></>}
            <span>Article</span>
          </nav>
          <div className="stack" style={{ gap: 12 }}>
            <span className="eyebrow" style={{ color: j?.color }}>Research article</span>
            <h1 style={{ fontSize: 32, lineHeight: 1.2 }}>{a.title}</h1>
            <ul className="row" style={{ listStyle: 'none', padding: 0, margin: 0, gap: '6px 18px' }}>
              {a.authors_full.map((p) => (
                <li key={p.name}>
                  {p.slug ? <Link to={`/authors/${p.slug}`} style={{ fontWeight: 600 }}>{p.name}</Link> : <strong>{p.name}</strong>}{p.is_corresponding && <span className="muted small" title="Corresponding author"> ✉</span>}
                  {p.affiliation && <div className="small muted">{p.affiliation}</div>}
                </li>
              ))}
            </ul>
            <div className="aitem__meta">
              {a.published_at && <span>Published {formatLongDate(a.published_at)}</span>}
              {a.pages && <span>pp. {a.pages.replace('-', '–')}</span>}
              {a.doi && <a href={`https://doi.org/${a.doi}`} target="_blank" rel="noreferrer">doi.org/{a.doi}</a>}
            </div>
          </div>

          <div className="row">
            {a.pdf_url && <a className="btn btn--primary" href={a.pdf_url}>Download PDF</a>}
            <a className="btn" href="#cite">Cite this article</a>
          </div>

          <section className="card">
            <h2 style={{ fontSize: 20, marginBottom: 12 }}>Abstract</h2>
            <div className="prose" dangerouslySetInnerHTML={{ __html: a.abstract_html }} />
            {a.keywords.length > 0 && (
              <div className="row" style={{ gap: 8, marginTop: 8 }}>
                <span className="small muted">Keywords</span>
                {a.keywords.map((k) => <Link key={k} className="kw" to={`/articles/search?q=${encodeURIComponent(k)}`}>{k}</Link>)}
              </div>
            )}
          </section>

          <Cite a={a} />

          {a.references.length > 0 && (
            <section className="card">
              <h2 style={{ fontSize: 20, marginBottom: 12 }}>References</h2>
              <ol className="refs">{a.references.map((r, i) => <li key={i}>{r}</li>)}</ol>
            </section>
          )}

          {a.related.length > 0 && (
            <section>
              <h2 style={{ fontSize: 20, marginBottom: 12 }}>More from {j?.short_name ?? 'this journal'}</h2>
              <div className="card"><div className="alist">{a.related.map((r) => <ArticleItem key={r.id} a={r} showJournal={false} />)}</div></div>
            </section>
          )}
        </article>

        <aside className="stack">
          {j && (
            <section className="side-card">
              <span className="eyebrow" style={{ color: j.color }}>{j.short_name}</span>
              <Link to={`/journals/${j.slug}`} style={{ fontWeight: 600, color: 'var(--ink)' }}>{j.name}</Link>
              <dl className="kv">
                {a.issue && <><dt>Issue</dt><dd><Link to={`/journals/${j.slug}/issues/${a.issue.id}`}>{a.issue.label}</Link></dd></>}
                {j.issn_online && <><dt>e-ISSN</dt><dd>{j.issn_online}</dd></>}
                {j.issn_print && <><dt>ISSN</dt><dd>{j.issn_print}</dd></>}
              </dl>
            </section>
          )}
          <Share title={a.title} />
          <section className="side-card">
            <h2>Readership</h2>
            <dl className="kv">
              <dt>Views</dt><dd>{a.views.toLocaleString()}</dd>
              <dt>Downloads</dt><dd>{a.downloads.toLocaleString()}</dd>
            </dl>
          </section>
        </aside>
      </div>
    </>
  )
}

function Share({ title }: { title: string }) {
  const toast = useToast()
  const url = window.location.origin + window.location.pathname
  const u = encodeURIComponent(url), t = encodeURIComponent(title)
  const links = [
    ['WhatsApp', `https://wa.me/?text=${t}%20${u}`], ['Facebook', `https://www.facebook.com/sharer/sharer.php?u=${u}`],
    ['X', `https://x.com/intent/post?text=${t}&url=${u}`], ['LinkedIn', `https://www.linkedin.com/sharing/share-offsite/?url=${u}`],
    ['Email', `mailto:?subject=${t}&body=${u}`],
  ]
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); toast('Link copied') } catch { toast('Copy the address from your browser instead', 'error') }
  }
  return (
    <section className="side-card">
      <h2>Share</h2>
      <div className="row small" style={{ gap: '8px 14px' }}>
        {links.map(([name, href]) => <a key={name} href={href} target="_blank" rel="noreferrer">{name}</a>)}
      </div>
      <button type="button" className="btn btn--sm" onClick={copy}>Copy link</button>
    </section>
  )
}

const FORMATS = [['apa', 'APA'], ['ieee', 'IEEE'], ['bibtex', 'BibTeX'], ['ris', 'RIS']] as const

function Cite({ a }: { a: ArticleData }) {
  const toast = useToast()
  const [fmt, setFmt] = useState<(typeof FORMATS)[number][0]>('apa')
  const text = fmt === 'apa' ? a.citation : a[fmt]
  const code = fmt === 'bibtex' || fmt === 'ris'
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); toast('Citation copied') } catch { toast('Select the text to copy it', 'error') }
  }
  return (
    <section className="card stack" id="cite" style={{ gap: 12 }}>
      <div className="spread">
        <h2 style={{ fontSize: 20 }}>Cite this article</h2>
        <div className="segmented" role="group" aria-label="Citation format">
          {FORMATS.map(([k, label]) => <button key={k} type="button" aria-pressed={fmt === k} onClick={() => setFmt(k)}>{label}</button>)}
        </div>
      </div>
      <pre className={`cite ${code ? 'mono' : ''}`}>{text}</pre>
      <div className="row" style={{ gap: 8 }}>
        <button type="button" className="btn btn--sm" onClick={copy}>Copy citation</button>
        {code && <a className="btn btn--sm" download={`article-${a.id}.${fmt === 'ris' ? 'ris' : 'bib'}`}
          href={`data:text/plain;charset=utf-8,${encodeURIComponent(text)}`}>Download file</a>}
      </div>
      {fmt === 'ris' && <span className="small muted">Opens in Zotero, Mendeley and EndNote.</span>}
    </section>
  )
}
