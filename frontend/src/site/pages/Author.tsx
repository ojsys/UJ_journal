import { useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { pub, useTitle } from '../hooks'
import { ArticleItem, PageState } from '../parts'
import type { ArticleCard } from '../types'

export default function AuthorPage() {
  const { slug = '' } = useParams()
  const { data: a, isLoading, error } = useQuery({
    queryKey: ['public', 'author', slug],
    queryFn: () => pub<{ name: string; affiliation: string; articles: ArticleCard[] }>(`authors/${slug}/`),
  })
  useTitle(a?.name)
  if (!a) return <PageState isLoading={isLoading} error={error} />
  return (
    <div className="wrap section stack" style={{ gap: 24 }}>
      <div>
        <span className="eyebrow">Author</span>
        <h1 style={{ marginTop: 6 }}>{a.name}</h1>
        {a.affiliation && <p className="muted" style={{ marginTop: 6 }}>{a.affiliation}</p>}
      </div>
      <section>
        <div className="section__head"><h2>{a.articles.length} article{a.articles.length === 1 ? '' : 's'}</h2></div>
        <div className="card"><div className="alist">{a.articles.map((x) => <ArticleItem key={x.id} a={x} />)}</div></div>
      </section>
      <p className="small muted">Articles are matched by the name printed on them, so people who share a name appear together.</p>
    </div>
  )
}
