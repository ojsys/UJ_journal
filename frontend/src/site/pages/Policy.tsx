import { useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { formatLongDate, pub, useTitle } from '../hooks'
import { PageState } from '../parts'
import type { JournalNav } from '../types'

export default function PolicyPage() {
  const { slug = '', page = '' } = useParams()
  const { data, isLoading, error } = useQuery({
    queryKey: ['public', 'page', slug, page],
    queryFn: () => pub<{ journal: JournalNav; title: string; content: string; updated_at: string }>(`journals/${slug}/pages/${page}/`),
  })
  useTitle(data && `${data.title} · ${data.journal.short_name}`)
  if (!data) return <PageState isLoading={isLoading} error={error} />
  return (
    <div className="wrap section" style={{ maxWidth: 820 }}>
      <article className="card">
        <h2 style={{ fontSize: 26, marginBottom: 6 }}>{data.title}</h2>
        <p className="small muted" style={{ marginBottom: 20 }}>Last updated {formatLongDate(data.updated_at)}</p>
        <div className="prose" dangerouslySetInnerHTML={{ __html: data.content }} />
      </article>
    </div>
  )
}
