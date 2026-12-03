import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { useMutation, useQuery } from '@tanstack/react-query'
import { api, get } from '../../api/client'
import { Input, Skeleton, TextArea } from '../../components/ui'
import { useTitle } from '../hooks'
import { FilePick, useFormErrors } from './parts'
import type { JournalTag } from '../types'

export default function ApplyPage() {
  useTitle('Volunteer as a reviewer')
  const { pathname } = useLocation()
  const nav = useNavigate()
  const { data, isLoading } = useQuery({ queryKey: ['apply'], queryFn: () => get<{ open: boolean; journals: (JournalTag & { id: number })[] }>('/reviewer-apply/') })
  const [d, setD] = useState({ first_name: '', last_name: '', email: '', affiliation: '', position: '', qualifications: '', expertise_areas: '', statement: '', website: '' })
  const [journals, setJournals] = useState<number[]>([])
  const [cv, setCv] = useState<File | null>(null)
  const { errors, onError } = useFormErrors()
  const set = (k: keyof typeof d) => (e: { target: { value: string } }) => setD({ ...d, [k]: e.target.value })
  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      Object.entries(d).forEach(([k, v]) => fd.set(k, v))
      journals.forEach((j) => fd.append('journals_of_interest', String(j)))
      if (cv) fd.set('cv', cv)
      return api('/reviewer-apply/', { method: 'POST', body: fd })
    },
    onSuccess: () => { nav('/reviewers/apply/thanks/'); window.scrollTo(0, 0) }, onError,
  })

  if (pathname.includes('/thanks')) {
    return <div className="wrap section" style={{ maxWidth: 640 }}><div className="card stack">
      <h1 style={{ fontSize: 24 }}>Thank you for applying</h1>
      <p>We’ve emailed you a confirmation. The editors review applications regularly and will be in touch.</p>
      <Link className="btn" to="/">Back to the home page</Link></div></div>
  }
  if (isLoading) return <div className="wrap section"><Skeleton /></div>
  if (!data?.open) {
    return <div className="wrap section" style={{ maxWidth: 640 }}><div className="card stack">
      <h1 style={{ fontSize: 24 }}>Applications are closed</h1>
      <p>We aren’t taking new reviewer applications right now. Please check back later.</p></div></div>
  }
  return (
    <div className="wrap section" style={{ maxWidth: 820 }}>
      <form className="stack" style={{ gap: 20 }} onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
        <div><h1>Volunteer as a peer reviewer</h1><p className="muted" style={{ marginTop: 6 }}>
          Reviewers keep our journals rigorous. Tell us about your expertise; no account is needed.</p></div>
        <section className="card stack">
          <div className="grid-2">
            <Input label="First name" required value={d.first_name} error={errors.first_name} onChange={set('first_name')} />
            <Input label="Last name" required value={d.last_name} error={errors.last_name} onChange={set('last_name')} />
          </div>
          <Input label="Email" type="email" required value={d.email} error={errors.email} onChange={set('email')} />
          <div className="grid-2">
            <Input label="Institution" value={d.affiliation} error={errors.affiliation} onChange={set('affiliation')} placeholder="University of Jos" />
            <Input label="Position" value={d.position} error={errors.position} onChange={set('position')} placeholder="e.g. Senior Lecturer" />
          </div>
          <TextArea label="Areas of expertise" rows={2} value={d.expertise_areas} error={errors.expertise_areas} onChange={set('expertise_areas')} hint="Separate with commas, e.g. Phonology, Sociolinguistics" />
          <TextArea label="Qualifications" rows={3} value={d.qualifications} error={errors.qualifications} onChange={set('qualifications')} hint="Degrees, key publications, review experience." />
          <TextArea label="Why would you like to review for us?" rows={4} value={d.statement} error={errors.statement} onChange={set('statement')} />
          <fieldset className="stack" style={{ border: 0, padding: 0, margin: 0, gap: 6 }}>
            <legend style={{ fontWeight: 600, fontSize: 14, marginBottom: 6 }}>Journals you’d like to review for (optional)</legend>
            {data.journals.map((j) => (
              <label key={j.id} className="check"><input type="checkbox" checked={journals.includes(j.id)}
                onChange={(e) => setJournals((l) => (e.target.checked ? [...l, j.id] : l.filter((x) => x !== j.id)))} /> {j.name}</label>
            ))}
          </fieldset>
          <FilePick label="CV (optional)" accept=".pdf,.doc,.docx" hint="PDF or Word, up to 10 MB." file={cv} onFile={setCv} error={errors.cv} />
          <label className="sr-only" aria-hidden="true">Leave this blank<input tabIndex={-1} autoComplete="off" value={d.website} onChange={set('website')} /></label>
        </section>
        {errors.detail && <div className="alert alert--error" role="alert">{errors.detail}</div>}
        <div><button className="btn btn--primary" type="submit" disabled={m.isPending}>{m.isPending ? 'Sending…' : 'Send application'}</button></div>
      </form>
    </div>
  )
}
