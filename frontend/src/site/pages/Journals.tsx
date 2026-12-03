import { useQuery } from '@tanstack/react-query'
import { pub, useTitle } from '../hooks'
import { JournalCardLink, PageState } from '../parts'
import type { JournalCard } from '../types'

export default function JournalsPage() {
  useTitle('Journals')
  const { data, isLoading, error } = useQuery({ queryKey: ['public', 'journals'], queryFn: () => pub<JournalCard[]>('journals/') })
  return (
    <div className="wrap section stack">
      <div><h1>Journals</h1><p className="muted" style={{ marginTop: 6 }}>Each journal has its own editors, scope and issues.</p></div>
      {data ? <div className="journal-cards">{data.map((j) => <JournalCardLink key={j.slug} j={j} />)}</div>
        : <PageState isLoading={isLoading} error={error} />}
    </div>
  )
}
