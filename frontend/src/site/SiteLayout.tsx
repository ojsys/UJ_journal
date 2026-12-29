import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { BookIcon } from '../components/ui'
import Analytics, { askAgain } from './Analytics'
import { useSite } from './hooks'

const SOCIAL: Record<string, string> = { facebook: 'Facebook', twitter: 'X', instagram: 'Instagram', linkedin: 'LinkedIn' }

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
            {site?.pages.some((p) => p.path === '/about/') && <NavLink to="/about/">About</NavLink>}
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
          <div className="site-foot__brand">
            <Link to="/" className="site-foot__name">
              {site?.logo ? <img src={site.logo} alt="" height={36} /> : <span className="brand__mark"><BookIcon size={18} /></span>}
              <strong>{site?.site_title ?? 'Jos eJournals'}</strong>
            </Link>
            <p>{site?.site_description || 'Peer-reviewed research from the University of Jos, free to read.'}</p>
            <address>
              {site?.postal_address && <span style={{ whiteSpace: 'pre-line' }}>{site.postal_address}</span>}
              {site?.contact_email && <a href={`mailto:${site.contact_email}`}>{site.contact_email}</a>}
              {site?.contact_phone && <a href={`tel:${site.contact_phone.replace(/\s/g, '')}`}>{site.contact_phone}</a>}
            </address>
            {site && Object.keys(site.social).length > 0 && (
              <span className="row" style={{ gap: 14 }}>
                {Object.entries(site.social).map(([k, url]) => <a key={k} href={url} rel="noreferrer" target="_blank">{SOCIAL[k] ?? k}</a>)}
              </span>
            )}
          </div>
          <FootLinks title="Journals">
            {site?.journals.map((j) => <Link key={j.slug} to={`/journals/${j.slug}`}>{j.name}</Link>)}
            <Link to="/archives">Archives</Link>
            <Link to="/articles/search?sort=views">Most read</Link>
            <Link to="/articles/search">Search articles</Link>
          </FootLinks>
          <FootLinks title="Authors">
            <Link to="/submissions/new/">Submit a manuscript</Link>
            <Link to="/submissions/">Track your submission</Link>
            {!site?.user && <Link to="/register/">Create an account</Link>}
          </FootLinks>
          <FootLinks title="Editors and reviewers">
            {site?.accept_reviewer_applications && <Link to="/reviewers/apply/">Volunteer as a reviewer</Link>}
            <Link to="/verify-certificate">Verify a certificate</Link>
            <Link to="/for-editors">Help for editors</Link>
          </FootLinks>
          <FootLinks title="About">
            {site?.pages.map((p) => <Link key={p.path} to={p.path}>{p.title}</Link>)}
            <Link to="/contact">Contact us</Link>
          </FootLinks>
        </div>
        <div className="wrap small site-foot__base">
          <span>{site?.footer_text || `© ${new Date().getFullYear()} ${site?.site_title ?? 'Jos eJournals'}`}</span>
          {site?.analytics_id && <button type="button" onClick={askAgain}>Cookie choices</button>}
        </div>
      </footer>
      <Analytics />
    </div>
  )
}

function FootLinks({ title, children }: { title: string; children: ReactNode }) {
  return <nav className="site-foot__links" aria-label={title}><strong>{title}</strong>{children}</nav>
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
