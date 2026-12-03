import { Link } from 'react-router'
import { useTitle } from '../hooks'

export default function NotFound() {
  useTitle('Page not found')
  return (
    <div className="wrap section stack" style={{ maxWidth: 640, paddingTop: 64 }}>
      <span className="eyebrow">404</span>
      <h1>We couldn’t find that page</h1>
      <p className="muted">It may have moved, or the link may be mistyped. Articles and issues that haven’t been published yet aren’t shown.</p>
      <div className="row">
        <Link className="btn btn--primary" to="/">Go to the home page</Link>
        <Link className="btn" to="/articles/search">Search articles</Link>
      </div>
    </div>
  )
}
