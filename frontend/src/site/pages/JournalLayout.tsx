import { NavLink, Outlet, useParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { pub } from '../hooks'
import { PageState } from '../parts'
import type { JournalHomeData } from '../types'

export const useJournal = (slug: string) =>
  useQuery({ queryKey: ['public', 'journal', slug], queryFn: () => pub<JournalHomeData>(`journals/${slug}/`) })

export default function JournalLayout() {
  const { slug = '' } = useParams()
  const { data: j, isLoading, error } = useJournal(slug)
  if (!j) return <PageState isLoading={isLoading} error={error} />
  return (
    <>
      <header className="jhead" style={{ background: j.color }}>
        <div className="wrap">
          <div className="jhead__top">
            {j.logo && <img className="jhead__logo" src={j.logo} alt="" />}
            <div>
              <span className="eyebrow" style={{ color: 'rgba(255,255,255,.8)' }}>{j.short_name}{j.issn_online && ` · e-ISSN ${j.issn_online}`}{j.issn_print && ` · ISSN ${j.issn_print}`}</span>
              <h1>{j.name}</h1>
              {j.tagline && <p>{j.tagline}</p>}
            </div>
            <a className="btn btn--light jhead__submit" href={`/journals/${slug}/submit/`}>Submit a paper</a>
          </div>
          <nav className="jtabs" aria-label={`${j.short_name} sections`}>
            <NavLink end to={`/journals/${slug}`}>Home</NavLink>
            <NavLink to={`/journals/${slug}/issues`}>Issues</NavLink>
            <NavLink to={`/journals/${slug}/editorial-board`}>Editorial board</NavLink>
            {j.pages.map((p) => <NavLink key={p.slug} to={`/journals/${slug}/p/${p.slug}`}>{p.title}</NavLink>)}
          </nav>
        </div>
      </header>
      <Outlet />
    </>
  )
}
