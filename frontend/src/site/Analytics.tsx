import { useEffect, useState } from 'react'
import { useLocation } from 'react-router'
import { useSite } from './hooks'

const KEY = 'analytics-choice'
// Signed-in, sign-in and emailed-link pages. Their titles and addresses are private.
const PRIVATE = /^\/(login|register|password-reset|profile|dashboard|submissions|my-assignments|assignments|guest-review|reviewers\/apply|auth|payments)/
const read = () => { try { return localStorage.getItem(KEY) } catch { return null } }
type Win = Window & Record<string, unknown> & { dataLayer?: unknown[] }

/** Lets the footer reopen the question. */
export const askAgain = () => window.dispatchEvent(new Event('analytics-ask'))

/** Google Analytics, only if an admin set an ID, the visitor agrees, and the page is public. */
export default function Analytics() {
  const { data: site } = useSite()
  const { pathname } = useLocation()
  const id = site?.analytics_id
  const [choice, setChoice] = useState(read)
  useEffect(() => {
    const ask = () => setChoice(null)
    window.addEventListener('analytics-ask', ask)
    return () => window.removeEventListener('analytics-ask', ask)
  }, [])
  useEffect(() => { if (id) setup(id, choice === 'yes') }, [id, choice])
  if (!id || choice || PRIVATE.test(pathname)) return null
  const choose = (v: 'yes' | 'no') => { try { localStorage.setItem(KEY, v) } catch { /* private window: ask again next time */ } setChoice(v) }
  return (
    <section className="consent" aria-label="Visitor statistics">
      <p>May we use Google Analytics to see which pages people read? It sets cookies. The site works the same either way.</p>
      <div className="row"><button type="button" className="btn btn--sm" onClick={() => choose('no')}>No thanks</button>
        <button type="button" className="btn btn--sm" onClick={() => choose('yes')}>Allow</button></div>
    </section>
  )
}

let allowed = false
let hooked = false
let loaded = false

function setup(id: string, ok: boolean) {
  allowed = ok
  const w = window as unknown as Win
  const update = (url: string) => {
    const open = allowed && !PRIVATE.test(new URL(url, location.href).pathname)
    w[`ga-disable-${id}`] = !open
    if (open && !loaded) load(id, w)
  }
  if (!hooked) {
    // Google's script counts page changes by watching the history. Ours is attached first,
    // so tracking is already off by the time a private page's address appears.
    hooked = true
    for (const name of ['pushState', 'replaceState'] as const) {
      const original = history[name]
      history[name] = function (this: History, state: unknown, title: string, url?: string | URL | null) {
        if (url) update(String(url))
        return original.call(this, state, title, url)
      }
    }
    window.addEventListener('popstate', () => update(location.href))
  }
  update(location.href)
}

function load(id: string, w: Win) {
  loaded = true
  w.dataLayer = w.dataLayer ?? []
  // Google's script expects the arguments object itself, not an array.
  function gtag(..._args: unknown[]) { w.dataLayer!.push(arguments) } // eslint-disable-line prefer-rest-params
  gtag('js', new Date())
  gtag('config', id)
  const s = document.createElement('script')
  s.async = true
  s.src = `https://www.googletagmanager.com/gtag/js?id=${id}`
  document.head.appendChild(s)
}
