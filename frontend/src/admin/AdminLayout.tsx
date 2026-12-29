import { useEffect } from 'react'
import { NavLink, Outlet } from 'react-router'
import { PRODUCTION, goToLogin, useMe } from '../api/auth'
import { BookIcon, Skeleton } from '../components/ui'

const NAV: { to: string; label: string; superOnly?: boolean; production?: boolean }[] = [
  { to: 'dashboard', label: 'Dashboard' },
  { to: 'journals', label: 'Journals' },
  { to: 'issues', label: 'Volumes & issues' },
  { to: 'articles', label: 'Articles' },
  { to: 'submissions', label: 'Submissions' },
  { to: 'reviewers', label: 'Reviewers' },
  { to: 'board', label: 'Editorial boards' },
  { to: 'fees', label: 'Fees & payments', production: true },
  { to: 'users', label: 'Users & roles', superOnly: true },
  { to: 'emails', label: 'Email templates', superOnly: true },
  { to: 'pages', label: 'Site pages', superOnly: true },
  { to: 'settings', label: 'Site settings', superOnly: true },
]

export default function AdminLayout() {
  const { data: me, isLoading, error } = useMe()

  useEffect(() => {
    if (me && !me.authenticated) goToLogin()
  }, [me])

  if (isLoading || (me && !me.authenticated)) {
    return <div className="admin-main"><Skeleton /></div>
  }
  if (error) {
    return <div className="admin-main"><div className="alert alert--error">Could not load your account. Refresh to try again.</div></div>
  }
  const isStaff = me!.is_super_admin || (me!.journals?.length ?? 0) > 0
  if (!isStaff) {
    return (
      <div className="admin-main">
        <h1>No access</h1>
        <p>Your account doesn't have an editorial role. <a href="/dashboard/">Go to your dashboard</a>.</p>
      </div>
    )
  }

  const handlesPayments = me!.journals?.some((j) => j.roles.some((r) => PRODUCTION.includes(r)))

  return (
    <div className="admin">
      <nav aria-label="Admin" className="admin-nav">
        <div className="admin-nav__brand"><BookIcon />eJournals Admin</div>
        {NAV.filter((n) => me!.is_super_admin || !(n.superOnly || (n.production && !handlesPayments))).map((n) => (
          <NavLink key={n.to} to={n.to} className={({ isActive }) => (isActive ? 'active' : '')}>
            {n.label}
          </NavLink>
        ))}
        <div className="admin-nav__foot">
          <div className="admin-nav__user">Signed in as {me!.name}</div>
          <a href="/for-editors/">Help for editors ↗</a>
          <a href="/">View public site ↗</a>
          <a href="/logout/">Sign out</a>
        </div>
      </nav>
      <main className="admin-main">
        <Outlet />
      </main>
    </div>
  )
}
