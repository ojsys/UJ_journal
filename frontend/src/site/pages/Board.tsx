import { useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { pub, useTitle } from '../hooks'
import { PageState } from '../parts'
import type { BoardMember, JournalNav } from '../types'

export default function BoardPage() {
  const { slug = '' } = useParams()
  const { data, isLoading, error } = useQuery({
    queryKey: ['public', 'board', slug],
    queryFn: () => pub<{ journal: JournalNav; sections: { label: string; members: BoardMember[] }[] }>(`journals/${slug}/board/`),
  })
  useTitle(data && `Editorial board · ${data.journal.short_name}`)
  if (!data) return <PageState isLoading={isLoading} error={error} />
  return (
    <div className="wrap section stack" style={{ gap: 32 }}>
      <h2 style={{ fontSize: 24 }}>Editorial board</h2>
      {data.sections.length === 0 && <p className="muted">The editorial board hasn’t been published yet.</p>}
      {data.sections.map((s) => (
        <section key={s.label} className="stack" style={{ gap: 12 }}>
          <h3 className="eyebrow">{s.label}</h3>
          <div className="people">
            {s.members.map((m, i) => (
              <div key={i} className="card person">
                {m.photo ? <img className="person__photo" src={m.photo} alt="" /> : <span className="person__photo">{m.initials}</span>}
                <div className="stack" style={{ gap: 2 }}>
                  <strong>{m.name}</strong>
                  {m.position && <span className="small" style={{ fontWeight: 500 }}>{m.position}</span>}
                  {(m.affiliation || m.country) && <span className="small muted">{[m.affiliation, m.country].filter(Boolean).join(', ')}</span>}
                  {m.orcid && <a className="small" href={m.orcid.startsWith('http') ? m.orcid : `https://orcid.org/${m.orcid}`} target="_blank" rel="noreferrer">ORCID</a>}
                  {m.bio && <details className="small"><summary style={{ cursor: 'pointer' }}>Biography</summary><div className="prose small" dangerouslySetInnerHTML={{ __html: m.bio }} /></details>}
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
