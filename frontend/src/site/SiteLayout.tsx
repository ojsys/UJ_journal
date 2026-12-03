import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { BookIcon } from '../components/ui'
import { useSite } from './hooks'

export default function SiteLayout() {
  const { data: site } = useSite()
  const { pathname } = useLocation()
  const [menu, setMenu] = useState(false)
  useEffect(() => { setMenu(false); window.scrollTo(0, 0) }, [pathname])

  return (
    <div className="site">
      <a className="skip-link" href="#main">Skip to content</a>
      {site?.call_for_papers && <div className="cfp" role="note">{site.call_for_papers}</div>}
      <header className="site-head">
        <div className="wrap site-head__bar">
          <Link to="/" className="brand">
            {site?.logo ? <img src={site.logo} alt="" height={32} /> : <span className="brand__mark"><BookIcon size={18} /></span>}
            <span>{site?.site_title ?? 'Jos eJournals'}</span>
          </Link>
          <button type="button" className="site-head__toggle" aria-expanded={menu} aria-controls="site-nav" onClick={() => setMenu((m) => !m)}>
            Menu
          </button>
          <nav id="site-nav" aria-label="Main" className={`site-nav ${menu ? 'is-open' : ''}`}>
            <JournalsMenu />
            <NavLink to="/archives">Archives</NavLink>
            <NavLink to="/articles/search">Search</NavLink>
            <span className="site-nav__spacer" />
            <Account />
            <Link className="btn btn--primary btn--sm" to="/submissions/new/">Submit a manuscript</Link>
          </nav>
        </div>
      </header>

      <main id="main" tabIndex={-1}>
        <Outlet />
      </main>

      <footer className="site-foot">
        <div className="wrap site-foot__grid">
          <div className="stack" style={{ gap: 8 }}>
            <strong>{site?.site_title ?? 'Jos eJournals'}</strong>
            {site?.site_description && <p className="small">{site.site_description}</p>}
          </div>
          <div className="stack" style={{ gap: 6 }}>
            <strong>Journals</strong>
            {site?.journals.map((j) => <Link key={j.slug} to={`/journals/${j.slug}`}>{j.name}</Link>)}
          </div>
          <div className="stack" style={{ gap: 6 }}>
            <strong>Get involved</strong>
            <Link to="/submissions/new/">Submit a manuscript</Link>
            {site?.accept_reviewer_applications && <Link to="/reviewers/apply/">Volunteer as a reviewer</Link>}
            <Link to="/archives">Archives</Link>
          </div>
          <address className="stack" style={{ gap: 6, fontStyle: 'normal' }}>
            <strong>Contact</strong>
            {site?.postal_address && <span style={{ whiteSpace: 'pre-line' }}>{site.postal_address}</span>}
            {site?.contact_email && <a href={`mailto:${site.contact_email}`}>{site.contact_email}</a>}
            {site?.contact_phone && <a href={`tel:${site.contact_phone.replace(/\s/g, '')}`}>{site.contact_phone}</a>}
            {site && Object.keys(site.social).length > 0 && (
              <span className="row" style={{ gap: 12 }}>
                {Object.entries(site.social).map(([k, url]) => <a key={k} href={url} rel="noreferrer" target="_blank" style={{ textTransform: 'capitalize' }}>{k}</a>)}
              </span>
            )}
          </address>
        </div>
        <div className="wrap small site-foot__base">
          {site?.footer_text || `© ${new Date().getFullYear()} ${site?.site_title ?? 'Jos eJournals'}`}
        </div>
      </footer>
    </div>
  )
}

function JournalsMenu() {
  const { data: site } = useSite()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close); document.addEventListener('keydown', close)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', close) }
  }, [open])
  return (
    <div className="menu" ref={ref}>
      <button type="button" className="menu__btn" aria-expanded={open} onClick={() => setOpen((o) => !o)}>Journals ▾</button>
      {open && (
        <div className="menu__list">
          {site?.journals.map((j) => (
            <Link key={j.slug} to={`/journals/${j.slug}`} onClick={() => setOpen(false)} className="menu__item">
              <span className="dot" style={{ background: j.color }} />
              <span><strong>{j.name}</strong>{j.tagline && <span className="small muted" style={{ display: 'block' }}>{j.tagline}</span>}</span>
            </Link>
          ))}
          <Link to="/journals" onClick={() => setOpen(false)} className="menu__item small">All journals →</Link>
        </div>
      )}
    </div>
  )
}

function Account() {
  const { data: site } = useSite()
  if (!site) return null
  if (!site.user) {
    return <>
      <NavLink to={`/login/?next=${encodeURIComponent(location.pathname)}`}>Sign in</NavLink>
      <NavLink to="/register/">Register</NavLink>
    </>
  }
  return <>
    {site.user.is_staff && <a href="/console/">Editorial console</a>}
    <NavLink to={site.user.is_staff ? '/dashboard/?as=author' : '/dashboard/'}>My dashboard</NavLink>
    <a href="/logout/">Sign out</a>
  </>
}
