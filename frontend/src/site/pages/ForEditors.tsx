import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { Input } from '../../components/ui'
import { useSite, useTitle } from '../hooks'

// Describes how this system behaves. Update it when the workflow changes.
const HELP: { topic: string; items: { q: string; a: string[] }[] }[] = [
  { topic: 'From submission to publication', items: [
    { q: 'What happens to a manuscript, step by step?', a: [
      '1. The author submits a Word file, and the journal’s editors get an email.',
      '2. An editor checks it, then uploads a review copy with the author’s name and affiliation removed.',
      '3. The editor assigns reviewers. The manuscript is now in review.',
      '4. When the reviews are in, an editor asks for revisions, or the Editor-in-Chief accepts or rejects it.',
      '5. An accepted manuscript is sent to production, which adds it to a draft issue.',
      '6. The author checks the typeset proof.',
      '7. Publishing the issue publishes every article in it, and the authors are emailed.'] },
    { q: 'Who can do what?', a: [
      'Editor-in-Chief: everything on their journal, including final decisions, issues and the board.',
      'Associate editor: prepares manuscripts, assigns reviewers and requests revisions, but can’t accept or reject.',
      'Managing editor: issues, articles, proofs and production.',
      'Super admin: every journal, plus users, fees, email templates, site pages and site settings.'] },
    { q: 'Can I reject a manuscript without sending it for review?', a: [
      'Yes. The Editor-in-Chief can reject at any point before a final decision. The author is emailed with your note.'] },
  ] },
  { topic: 'Reviewers', items: [
    { q: 'Why can’t I assign a reviewer yet?', a: [
      'Reviewers only ever receive a review copy, never the author’s original. Upload the review copy first and the button appears.'] },
    { q: 'Do reviewers need an account?', a: [
      'No. A guest reviewer gets a private link by email and reviews from there. Reviewers with accounts sign in and find the work on their dashboard.'] },
    { q: 'A reviewer has gone quiet. What can I do?', a: [
      'Open the manuscript and use “Send reminder” next to their name. If that doesn’t help, withdraw them and assign someone else.'] },
    { q: 'What does “at capacity” mean?', a: [
      'The reviewer already has as many active reviews as Site settings allow. You can still assign them if you confirm.'] },
    { q: 'Do reviewers get anything for their work?', a: [
      'They can download a certificate for each completed review. Anyone can check it from its code. It never names the manuscript, so it doesn’t reveal who reviewed what.'] },
  ] },
  { topic: 'Decisions', items: [
    { q: 'How many reviews do I need before deciding?', a: [
      'Aim for the number shown on the manuscript, which is set in Site settings. If the minimum is enforced, the system blocks “accept” and “request revisions” until that many reviews are in.',
      'It’s best to wait for every review and send one combined decision. Otherwise a late reviewer may comment on a version the author has already changed.'] },
    { q: 'When does the author see the reviews?', a: [
      'When you share them, or when you make a decision. Reviewers appear as “Reviewer 1”, “Reviewer 2”, never by name.'] },
    { q: 'The author has revised. How do I send it back to reviewers?', a: [
      'Open a new review round, upload a review copy of the revised manuscript, then assign reviewers. You can also decide without another round.'] },
  ] },
  { topic: 'Proofs and publishing', items: [
    { q: 'What is a proof, and how do I send one?', a: [
      'It’s the typeset PDF exactly as readers will see it. Once the manuscript is in production, use “Send proof to author” on the manuscript, or on the article in Volumes & issues.',
      'The author approves it or tells you what to correct. An approved proof becomes the article’s PDF automatically.'] },
    { q: 'Why won’t the issue publish?', a: [
      'Every article needs a PDF and can’t be a draft. If a proof is with the author, or they asked for corrections, the issue waits. Withdraw the proof to go ahead without an answer.',
      'Site settings can also require an approved proof for every submitted article.'] },
    { q: 'How do fees work?', a: [
      'A super admin sets each journal’s fees under Fees & payments. A journal can charge a processing fee on submission, a publication fee on acceptance, both or neither.',
      'With a processing fee, you hear about a new manuscript once it’s paid. Until then it shows as “Awaiting fee” and can only be rejected or have the fee waived.',
      'With a publication fee, the author is asked to pay when you send the manuscript to production. It continues once the payment clears. The Editor-in-Chief can waive either fee, with a reason.'] },
  ] },
]

export default function ForEditorsPage() {
  useTitle('Help for editors')
  const { data: site } = useSite()
  const [q, setQ] = useState('')
  const words = q.toLowerCase().split(/\s+/).filter(Boolean)
  const shown = HELP.map((t) => ({ ...t, items: t.items.filter((i) => {
    const text = `${i.q} ${i.a.join(' ')}`.toLowerCase()
    return words.every((w) => text.includes(w))
  }) })).filter((t) => t.items.length)
  return (
    <div className="wrap section stack" style={{ maxWidth: 820, gap: 24 }}>
      <div>
        <h1>Help for editors</h1>
        <p className="muted" style={{ marginTop: 8 }}>How manuscripts move from submission to publication.{site?.user?.is_staff && <> <a href="/console/">Open the console</a></>}</p>
      </div>
      <Input label="Search the questions" type="search" value={q} onChange={(e) => setQ(e.target.value)} />
      {shown.map((t) => (
        <section key={t.topic} className="card">
          <h2 style={{ fontSize: 20, marginBottom: 6 }}>{t.topic}</h2>
          {t.items.map((i) => <Question key={i.q + !!words.length} q={i.q} open={!!words.length}>{i.a.map((p) => <p key={p}>{p}</p>)}</Question>)}
        </section>
      ))}
      <div role="status">{shown.length === 0 && <p className="muted">No question matches. Try fewer words.</p>}</div>
      <p className="small muted">Still stuck?{site?.contact_email && <> Write to <a href={`mailto:${site.contact_email}`}>{site.contact_email}</a>.</>} Reviewing for us? <Link to="/verify-certificate">Check a reviewer certificate</Link>.</p>
    </div>
  )
}

function Question({ q, open, children }: { q: string; open: boolean; children: ReactNode }) {
  return <details className="faq" open={open}><summary>{q}</summary><div className="stack" style={{ gap: 8 }}>{children}</div></details>
}
