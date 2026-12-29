import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, get } from '../../api/client'
import { ErrorNote, Input, Skeleton, useToast } from '../../components/ui'
import RichText from '../../components/RichText'
import { useTitle } from '../hooks'
import { FilePick, useFormErrors } from './parts'
import type { AuthorRow, SubmitJournal } from './types'

export default function NewSubmissionPage() {
  useTitle('Submit a manuscript')
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const [params] = useSearchParams()
  const { data: journals, isLoading, error } = useQuery({ queryKey: ['submit-options'], queryFn: () => get<SubmitJournal[]>('/account/submit-options/') })
  const [journalId, setJournalId] = useState<number | null>(null)
  const [ticked, setTicked] = useState<Set<number>>(new Set())
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [cover, setCover] = useState('')
  const { errors, setErrors, onError } = useFormErrors()

  useEffect(() => {
    const want = Number(params.get('journal'))
    if (journals && want && journals.some((j) => j.id === want)) setJournalId(want)
    else if (journals?.length === 1) setJournalId(journals[0].id)
  }, [journals, params])
  const journal = journals?.find((j) => j.id === journalId)
  const missing = journal?.checklist.filter((c) => c.required && !ticked.has(c.id)) ?? []

  const pickFile = (f: File | null) => {
    setErrors((e) => ({ ...e, document: '' }))
    if (f && !/\.(docx?|DOCX?)$/.test(f.name)) { setErrors((e) => ({ ...e, document: 'Upload a Word document (.doc or .docx).' })); return }
    if (f && f.size > 10 * 1024 * 1024) { setErrors((e) => ({ ...e, document: 'The file must be 10 MB or smaller.' })); return }
    setFile(f)
    if (f && !title) setTitle(f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' '))
  }

  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      fd.set('journal', String(journalId)); fd.set('title', title); fd.set('cover_letter', cover)
      if (file) fd.set('document', file)
      ticked.forEach((id) => fd.append('checklist', String(id)))
      return api<AuthorRow>('/account/submissions/', { method: 'POST', body: fd })
    },
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: ['me'] })
      toast(s.fee_due ? `Saved as ${s.manuscript_id}. Pay the processing fee to send it to the editors.` : `Submitted as ${s.manuscript_id}. We’ve emailed you a confirmation.`)
      nav(`/submissions/${s.id}`)
    },
    onError,
  })
  const ready = journal && file && title.trim() && missing.length === 0

  return (
    <div className="wrap section" style={{ maxWidth: 820 }}>
      <form className="stack" style={{ gap: 24 }} onSubmit={(e) => { e.preventDefault(); if (ready) m.mutate() }}>
        <div><h1>Submit a manuscript</h1><p className="muted" style={{ marginTop: 6 }}>
          Your manuscript goes to the journal’s editors, who send an anonymised copy to peer reviewers. You can follow every step from your dashboard.</p></div>
        <ErrorNote error={error} />

        <section className="card stack">
          <h2 style={{ fontSize: 18 }}>1. Choose a journal</h2>
          {isLoading ? <Skeleton lines={3} /> : (
            <div className="stack" role="radiogroup" aria-label="Journal" style={{ gap: 8 }}>
              {journals?.map((j) => (
                <label key={j.id} className="choice">
                  <input type="radio" name="journal" checked={journalId === j.id} onChange={() => { setJournalId(j.id); setTicked(new Set()) }} />
                  <span className="stack" style={{ gap: 2 }}>
                    <strong><span style={{ color: j.color }}>{j.short_name}</span> · {j.name}</strong>
                    {j.tagline && <span className="small muted">{j.tagline}</span>}
                    {j.submission_fee && <span className="small">Processing fee, paid when you submit: {j.submission_fee}</span>}
                    {j.fee && <span className="small">Publication fee if accepted: {j.fee}</span>}
                  </span>
                </label>
              ))}
            </div>
          )}
          {errors.journal && <span className="field__error">{errors.journal}</span>}
        </section>

        {journal && journal.checklist.length > 0 && (
          <section className="card stack">
            <div><h2 style={{ fontSize: 18 }}>2. Before you submit</h2>
              <p className="small muted" style={{ marginTop: 4 }}>{journal.short_name} asks you to confirm these. Required ones are marked.</p></div>
            {journal.checklist.map((c) => (
              <label key={c.id} className="check" style={{ alignItems: 'flex-start' }}>
                <input type="checkbox" checked={ticked.has(c.id)}
                  onChange={(e) => setTicked((s) => { const n = new Set(s); if (e.target.checked) n.add(c.id); else n.delete(c.id); return n })} />
                <span>{c.text}{c.required && <span className="muted small"> (required)</span>}
                  {c.help_text && <span className="small muted" style={{ display: 'block' }}>{c.help_text}</span>}</span>
              </label>
            ))}
            {errors.checklist && <span className="field__error">{errors.checklist}</span>}
          </section>
        )}

        <section className="card stack">
          <h2 style={{ fontSize: 18 }}>{journal?.checklist.length ? '3' : '2'}. Your manuscript</h2>
          <FilePick label="Manuscript" accept=".doc,.docx" hint="Word (.doc or .docx), up to 10 MB."
            file={file} onFile={pickFile} error={errors.document} />
          <p className="small muted" style={{ margin: 0 }}>Submit your manuscript as it is, with your name on it. The editors anonymise it automatically before reviewers see it.</p>
          <Input label="Title" required value={title} error={errors.title} onChange={(e) => setTitle(e.target.value)} />
          <RichText label="Cover letter (optional)" value={cover} onChange={setCover} minHeight={160} maxWords={800}
            hint="Anything the editors should know: what the paper contributes, related work you’ve published, conflicts of interest." />
        </section>

        {journal?.submission_fee && <p className="notice notice--blue">After you submit, you’ll be asked to pay the {journal.submission_fee} processing fee. The editors start on your manuscript once it’s paid.</p>}
        <div className="spread">
          <Link to="/dashboard/">Cancel</Link>
          <div className="row">
            {!ready && <span className="small muted">{!journal ? 'Choose a journal' : !file ? 'Add your manuscript' : missing.length ? 'Confirm the required items' : 'Add a title'} to continue.</span>}
            <button className="btn btn--primary" type="submit" disabled={!ready || m.isPending}>{m.isPending ? 'Submitting…' : 'Submit manuscript'}</button>
          </div>
        </div>
      </form>
    </div>
  )
}
