import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError, del, get, patch, post } from '../../api/client'
import { can, PRODUCTION, useMe } from '../../api/auth'
import type { Article, ArticleAuthor, Issue, IssueDetail, Journal, Volume } from '../../api/types'
import {
  Dialog, ErrorNote, Input, PlusIcon, Skeleton, StatusPill, TextArea, UploadIcon, useToast,
} from '../../components/ui'
import RichText from '../../components/RichText'
import ProofPanel from '../../components/Proof'

const toNum = (s: string) => (Number.isFinite(+s) ? +s : 0)

export default function IssuesPage() {
  const [params, setParams] = useSearchParams()
  const { data: me } = useMe()
  const { data: journals } = useQuery({ queryKey: ['journals'], queryFn: () => get<Journal[]>('/journals/') })

  const journalId = Number(params.get('journal')) || journals?.[0]?.id
  const journal = journals?.find((j) => j.id === journalId)
  const issueId = Number(params.get('issue')) || undefined
  const editable = can(me, journalId, PRODUCTION)

  const select = (next: { journal?: number; issue?: number | null }) => {
    const p = new URLSearchParams(params)
    if (next.journal !== undefined) { p.set('journal', String(next.journal)); p.delete('issue') }
    if (next.issue === null) p.delete('issue')
    else if (next.issue !== undefined) p.set('issue', String(next.issue))
    setParams(p, { replace: true })
  }

  const volumes = useQuery({
    queryKey: ['volumes', journalId],
    queryFn: () => get<Volume[]>(`/journals/${journalId}/volumes/`),
    enabled: !!journalId,
  })

  // Default to the newest issue once the tree has loaded.
  useEffect(() => {
    if (!issueId && volumes.data?.[0]?.issues[0]) select({ issue: volumes.data[0].issues[0].id })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [volumes.data, issueId])

  return (
    <>
      <div className="page-head">
        <div><h1>Volumes &amp; issues</h1><p>Journal → Volume → Issue → Articles</p></div>
        {journals && journals.length > 1 && (
          <div role="tablist" aria-label="Journal" className="segmented">
            {journals.map((j) => (
              <button key={j.id} type="button" role="tab" aria-selected={j.id === journalId}
                onClick={() => select({ journal: j.id })}>
                <span className="swatch" style={{ background: j.color }} aria-hidden="true" />{j.short_name}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="columns">
        <VolumeTree
          journal={journal} volumes={volumes.data} loading={volumes.isLoading}
          selected={issueId} editable={editable} onSelect={(id) => select({ issue: id })}
        />
        <section className="col-main" aria-label="Selected issue">
          {issueId && journal
            ? <IssuePanel key={issueId} issueId={issueId} journal={journal} editable={editable}
                onDeleted={() => select({ issue: null })} />
            : !volumes.isLoading && (
              <div className="card empty">
                {volumes.data?.length === 0 ? 'No issues yet. Add a volume to get started.' : 'Choose an issue.'}
              </div>
            )}
        </section>
      </div>
    </>
  )
}

/* ------------------------------------------------------------ volume tree */

function VolumeTree({ journal, volumes, loading, selected, editable, onSelect }: {
  journal?: Journal; volumes?: Volume[]; loading: boolean; selected?: number; editable: boolean
  onSelect: (id: number) => void
}) {
  const qc = useQueryClient()
  const toast = useToast()
  const year = new Date().getFullYear()

  const create = useMutation({
    mutationFn: (body: Partial<Issue>) => post<Issue>('/issues/', { journal: journal!.id, year, ...body }),
    onSuccess: (issue) => {
      qc.invalidateQueries({ queryKey: ['volumes', journal!.id] })
      qc.invalidateQueries({ queryKey: ['journals'] })
      toast(`Added ${issue.label}`)
      onSelect(issue.id)
    },
    onError: (e) => toast(e.message, 'error'),
  })

  const nextVolume = String(Math.max(0, ...(volumes ?? []).map((v) => toNum(v.volume))) + 1)
  const nextIssue = (v: Volume) => String(Math.max(0, ...v.issues.map((i) => toNum(i.number))) + 1)

  return (
    <aside aria-label="Volumes" className="card col-narrow" style={{ padding: 18, gap: 14 }}>
      <div className="spread">
        <h2 style={{ fontSize: 15 }}>Volumes</h2>
        {editable && (
          <button type="button" className="btn btn--sm" disabled={!journal || create.isPending}
            onClick={() => create.mutate({ volume: nextVolume, number: '1' })}>+ Volume</button>
        )}
      </div>
      {loading && <Skeleton lines={4} />}
      {volumes?.map((v) => (
        <div key={v.volume} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div className="spread" style={{ padding: '6px 8px', fontWeight: 600, fontSize: 14 }}>
            <span>Volume {v.volume}</span><span className="muted" style={{ fontWeight: 400 }}>{v.year}</span>
          </div>
          {v.issues.map((i) => (
            <button key={i.id} type="button" className="list-btn" aria-pressed={i.id === selected}
              onClick={() => onSelect(i.id)}>
              <span>{i.number ? `Issue ${i.number}` : 'Single issue'}</span>
              <span className="small" style={{ fontWeight: 600, color: i.is_published ? 'var(--green)' : 'var(--amber)' }}>{i.status}</span>
            </button>
          ))}
          {editable && (
            <button type="button" className="btn btn--link btn--sm" style={{ justifyContent: 'flex-start', paddingLeft: 20 }}
              disabled={create.isPending}
              onClick={() => create.mutate({ volume: v.volume, number: nextIssue(v) })}>
              + Add issue to Volume {v.volume}
            </button>
          )}
        </div>
      ))}
    </aside>
  )
}

/* ------------------------------------------------------------ issue panel */

function IssuePanel({ issueId, journal, editable, onDeleted }: {
  issueId: number; journal: Journal; editable: boolean; onDeleted: () => void
}) {
  const qc = useQueryClient()
  const toast = useToast()
  const { data: issue, isLoading, error } = useQuery({
    queryKey: ['issue', issueId], queryFn: () => get<IssueDetail>(`/issues/${issueId}/`),
  })
  const [form, setForm] = useState<Article | 'new' | null>(null)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const formRef = useRef<HTMLFormElement>(null)

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['issue', issueId] })
    qc.invalidateQueries({ queryKey: ['volumes', journal.id] })
    qc.invalidateQueries({ queryKey: ['journals'] })
  }

  const publish = useMutation({
    mutationFn: () => post(`/issues/${issueId}/${issue?.is_published ? 'unpublish' : 'publish'}/`),
    onSuccess: () => { refresh(); toast(issue?.is_published ? 'Issue unpublished' : 'Issue published') },
    onError: (e) => toast(e.message, 'error'),
  })

  useEffect(() => {
    if (form) formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [form])

  if (isLoading) return <div className="card"><Skeleton /></div>
  if (error || !issue) return <ErrorNote error={error ?? 'Issue not found'} />

  const blocking = issue.articles.filter((a) => a.display_status === 'Draft' || a.display_status === 'Missing PDF')
  const title = `Volume ${issue.volume}${issue.number ? `, Issue ${issue.number}` : ''}`

  return (
    <>
      <div className="card spread" style={{ flexDirection: 'row' }}>
        <div className="row" style={{ gap: 16 }}>
          <span aria-hidden="true" style={{ width: 52, height: 68, borderRadius: 4, background: journal.color }} />
          <div>
            <div className="small muted">{journal.name}</div>
            <h2 style={{ fontSize: 22 }}>{title}{issue.title && <span className="muted" style={{ fontWeight: 400 }}> — {issue.title}</span>}</h2>
            <div className="small muted">
              {issue.year} · {issue.article_count} article{issue.article_count === 1 ? '' : 's'} · Status:{' '}
              <span style={{ fontWeight: 600, color: issue.is_published ? 'var(--green)' : 'var(--amber)' }}>{issue.status}</span>
              {!issue.is_published && issue.target_date && <> · Target {issue.target_date}</>}
            </div>
          </div>
        </div>
        <div className="row">
          {editable && <button type="button" className="btn" onClick={() => setSettingsOpen(true)}>Issue settings</button>}
          {issue.is_published && (
            <a className="btn" href={`/journals/${journal.slug}/issues/${issue.id}/`} target="_blank" rel="noreferrer">View on site ↗</a>
          )}
          {editable && (issue.is_published
            ? <button type="button" className="btn" disabled={publish.isPending} onClick={() => publish.mutate()}>Unpublish</button>
            : <button type="button" className="btn btn--success" disabled={publish.isPending || issue.articles.length === 0 || blocking.length > 0}
                title={blocking.length ? 'Every article needs a PDF and must not be a draft' : undefined}
                onClick={() => publish.mutate()}>Publish issue</button>)}
        </div>
      </div>

      {!issue.is_published && blocking.length > 0 && (
        <div className="alert alert--info">
          {blocking.length} article{blocking.length === 1 ? ' is' : 's are'} a draft or missing a PDF. Fix {blocking.length === 1 ? 'it' : 'them'} before publishing.
        </div>
      )}

      <div className="card card--flush">
        <div className="card__head">
          <h3>Articles in this issue</h3>
          {editable && (
            <button type="button" className="btn btn--primary" onClick={() => setForm(form ? null : 'new')}>
              <PlusIcon />{form ? 'Close form' : 'Add article'}
            </button>
          )}
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col" style={{ width: 36 }}>#</th>
                <th scope="col">Title &amp; authors</th>
                <th scope="col">Pages</th>
                <th scope="col">PDF</th>
                <th scope="col">Status</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {issue.articles.map((a, n) => (
                <tr key={a.id} className={form !== 'new' && form?.id === a.id ? 'is-selected' : ''}>
                  <td className="muted">{n + 1}</td>
                  <td>
                    <div style={{ fontWeight: 600 }}>{a.title}</div>
                    <div className="muted">{a.authors.map((x) => x.name).join(', ')}</div>
                  </td>
                  <td>{a.page_start}{a.page_end && `–${a.page_end}`}</td>
                  <td>{a.has_pdf
                    ? <a href={a.file_url!} target="_blank" rel="noreferrer" style={{ color: 'var(--green)', fontWeight: 600 }}>Uploaded</a>
                    : <span style={{ color: 'var(--amber)', fontWeight: 600 }}>Missing</span>}</td>
                  <td><StatusPill status={a.display_status} /></td>
                  <td style={{ textAlign: 'right' }}>
                    {editable && <button type="button" className="btn btn--link" onClick={() => setForm(a)}>Edit</button>}
                  </td>
                </tr>
              ))}
              {issue.articles.length === 0 && (
                <tr><td colSpan={6} className="empty">No articles yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {form && (
        <ArticleForm
          key={form === 'new' ? 'new' : form.id}
          ref={formRef}
          issue={issue} issueTitle={title} article={form === 'new' ? null : form}
          onClose={() => setForm(null)}
          onSaved={() => { refresh(); setForm(null) }}
        />
      )}

      {settingsOpen && (
        <IssueSettings issue={issue} onClose={() => setSettingsOpen(false)}
          onSaved={() => { refresh(); setSettingsOpen(false) }}
          onDeleted={() => {
            qc.invalidateQueries({ queryKey: ['volumes', journal.id] })
            qc.invalidateQueries({ queryKey: ['journals'] })
            setSettingsOpen(false); onDeleted()
          }} />
      )}
    </>
  )
}

/* --------------------------------------------------------- issue settings */

function IssueSettings({ issue, onClose, onSaved, onDeleted }: {
  issue: IssueDetail; onClose: () => void; onSaved: () => void; onDeleted: () => void
}) {
  const toast = useToast()
  const [d, setD] = useState({
    volume: issue.volume, number: issue.number, year: String(issue.year), title: issue.title,
    description: issue.description, target_date: issue.target_date ?? '',
    planned_articles: issue.planned_articles?.toString() ?? '',
  })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const set = (k: keyof typeof d, v: string) => setD((x) => ({ ...x, [k]: v }))

  const save = useMutation({
    mutationFn: () => patch(`/issues/${issue.id}/`, {
      ...d, year: Number(d.year), target_date: d.target_date || null,
      planned_articles: d.planned_articles ? Number(d.planned_articles) : null,
    }),
    onSuccess: () => { toast('Issue saved'); onSaved() },
    onError: (e) => { if (e instanceof ApiError && e.status === 400) setErrors(e.fieldErrors); else toast(e.message, 'error') },
  })
  const remove = useMutation({
    mutationFn: () => del(`/issues/${issue.id}/`),
    onSuccess: () => { toast('Issue deleted'); onDeleted() },
    onError: (e) => toast(e.message, 'error'),
  })

  return (
    <Dialog title="Issue settings" onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
        {errors.non_field_errors && <div className="alert alert--error">{errors.non_field_errors}</div>}
        <div className="grid-3">
          <Input label="Volume" required value={d.volume} error={errors.volume} onChange={(e) => set('volume', e.target.value)} />
          <Input label="Issue" value={d.number} error={errors.number} onChange={(e) => set('number', e.target.value)} />
          <Input label="Year" type="number" required value={d.year} error={errors.year} onChange={(e) => set('year', e.target.value)} />
        </div>
        <Input label="Special issue title (optional)" value={d.title} onChange={(e) => set('title', e.target.value)} />
        <RichText label="Description" value={d.description} minHeight={100} hint="Shown on the issue’s public page, e.g. the theme of a special issue."
          onChange={(html) => set('description', html)} />
        {!issue.is_published && (
          <div className="grid-2">
            <Input label="Target publication date" type="date" value={d.target_date} onChange={(e) => set('target_date', e.target.value)} />
            <Input label="Planned articles" type="number" min={0} value={d.planned_articles} onChange={(e) => set('planned_articles', e.target.value)} />
          </div>
        )}
        <div className="spread">
          {!issue.is_published
            ? <button type="button" className="btn btn--danger" disabled={remove.isPending}
                onClick={() => { if (window.confirm(`Delete ${issue.label} and its ${issue.articles.length} article(s)?`)) remove.mutate() }}>
                Delete issue</button>
            : <span />}
          <div className="row">
            <button type="button" className="btn" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn--primary" disabled={save.isPending}>Save</button>
          </div>
        </div>
      </form>
    </Dialog>
  )
}

/* ----------------------------------------------------------- article form */

const blankAuthor = (corresponding = false): ArticleAuthor =>
  ({ name: '', affiliation: '', email: '', is_corresponding: corresponding })

type ArticleFormProps = {
  /** The issue it belongs to; ``null`` for an older article not yet in any issue. */
  issue: { id: number } | null; issueTitle: string; article: Article | null
  /** Needed when ``issue`` is null, to offer that journal's issues. */
  journalId?: number
  onClose: () => void; onSaved: () => void
  ref?: React.Ref<HTMLFormElement>
}

export function ArticleForm({ issue, issueTitle, article, onClose, onSaved, ref, journalId }: ArticleFormProps) {
  const toast = useToast()
  const qc = useQueryClient()
  const published = article?.status === 'published'
  const [proof, setProof] = useState(article?.proof)
  const [d, setD] = useState({
    title: article?.title ?? '', abstract: article?.abstract ?? '', keywords: article?.keywords ?? '',
    page_start: article?.page_start ?? '', page_end: article?.page_end ?? '', doi: article?.doi ?? '',
    publication_date: article?.published_at?.slice(0, 10) ?? '', references: article?.references ?? '',
  })
  const [authors, setAuthors] = useState<ArticleAuthor[]>(article?.authors.length ? article.authors : [blankAuthor(true)])
  const [file, setFile] = useState<File | null>(null)
  const [placeIn, setPlaceIn] = useState<string>('')
  const { data: journalIssues } = useQuery({
    queryKey: ['journal-volumes', journalId], enabled: !issue && !!journalId,
    queryFn: () => get<{ volume: string; issues: { id: number; number: string; year: number; is_published: boolean }[] }[]>(`/journals/${journalId}/volumes/`),
  })
  const [over, setOver] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const set = (k: keyof typeof d, v: string) => setD((x) => ({ ...x, [k]: v }))
  const setAuthor = (i: number, patchA: Partial<ArticleAuthor>) =>
    setAuthors((list) => list.map((a, j) => (j === i ? { ...a, ...patchA } : a)))

  const save = useMutation({
    mutationFn: (draft: boolean) => {
      const fd = new FormData()
      const target = issue?.id ?? (placeIn ? Number(placeIn) : null)
      if (target) fd.set('issue', String(target))
      for (const [k, v] of Object.entries(d)) if (v !== '' || k !== 'publication_date') fd.set(k, v)
      fd.set('authors', JSON.stringify(authors.filter((a) => a.name.trim())))
      fd.set('draft', String(draft))
      if (file) fd.set('file', file)
      return article
        ? api<Article>(`/articles/${article.id}/`, { method: 'PATCH', body: fd })
        : api<Article>('/articles/', { method: 'POST', body: fd })
    },
    onSuccess: (a) => { toast(article ? `Saved “${a.title}”` : `Added “${a.title}”`); onSaved() },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 400) { setErrors(e.fieldErrors); toast('Check the highlighted fields', 'error') }
      else toast(e.message, 'error')
    },
  })
  const remove = useMutation({
    mutationFn: () => del(`/articles/${article!.id}/`),
    onSuccess: () => { toast('Article deleted'); onSaved() },
    onError: (e) => toast(e.message, 'error'),
  })

  const pickFile = (f: File | undefined) => {
    if (!f) return
    if (!f.name.toLowerCase().endsWith('.pdf')) { toast('Upload a PDF file', 'error'); return }
    if (f.size > 20 * 1024 * 1024) { toast('The PDF must be 20 MB or smaller', 'error'); return }
    setFile(f)
  }

  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate(false) }
  const authorError = useMemo(() => errors.authors, [errors])

  return (
    <form ref={ref} className="card" style={{ padding: 24 }} onSubmit={submit} aria-labelledby="art-h">
      <div className="spread">
        <h3 id="art-h" style={{ fontSize: 18 }}>{article ? 'Edit article' : `New article in ${issueTitle}`}</h3>
        {article && <StatusPill status={article.display_status} />}
      </div>
      {!issue && (
        <div className="alert alert--info stack" style={{ gap: 8 }}>
          <span>This article isn’t in any issue, so readers can’t find it from an issue’s table of contents.</span>
          <label className="row small" style={{ gap: 8 }}>Place it in
            <select className="select" style={{ width: 'auto' }} value={placeIn} onChange={(e) => setPlaceIn(e.target.value)}>
              <option value="">Leave outside issues</option>
              {journalIssues?.flatMap((v) => v.issues.map((i) => (
                <option key={i.id} value={i.id}>Vol. {v.volume}{i.number && `, No. ${i.number}`} ({i.year}){i.is_published ? '' : ' · draft'}</option>
              )))}
            </select>
          </label>
        </div>
      )}
      <Input label="Title" required value={d.title} error={errors.title} onChange={(e) => set('title', e.target.value)} />

      <fieldset className="group">
        <legend>Authors (in order)</legend>
        {authors.map((a, i) => (
          <div key={i} className="stack" style={{ gap: 8, paddingBottom: i < authors.length - 1 ? 12 : 0, borderBottom: i < authors.length - 1 ? '1px solid var(--divider)' : 0 }}>
            <div className="grid-3">
              <Input label="Name" required={i === 0} value={a.name} onChange={(e) => setAuthor(i, { name: e.target.value })} />
              <Input label="Affiliation" value={a.affiliation} onChange={(e) => setAuthor(i, { affiliation: e.target.value })} />
              <Input label="Email" type="email" value={a.email} onChange={(e) => setAuthor(i, { email: e.target.value })} />
            </div>
            <div className="spread">
              <label className="check" style={{ fontSize: 13 }}>
                <input type="checkbox" checked={a.is_corresponding} aria-label={`Corresponding author${a.name ? `: ${a.name}` : ''}`}
                  onChange={(e) => setAuthor(i, { is_corresponding: e.target.checked })} /> Corresponding author
              </label>
              <div className="row" style={{ gap: 4 }}>
                {i > 0 && <button type="button" className="btn btn--link btn--sm" aria-label={`Move ${a.name || 'author'} up`}
                  onClick={() => setAuthors((l) => { const c = [...l]; [c[i - 1], c[i]] = [c[i], c[i - 1]]; return c })}>↑ Up</button>}
                {authors.length > 1 && <button type="button" className="btn btn--link btn--sm" style={{ color: 'var(--red)' }}
                  onClick={() => setAuthors((l) => l.filter((_, j) => j !== i))}>Remove</button>}
              </div>
            </div>
          </div>
        ))}
        {authorError && <span className="field__error">{authorError}</span>}
        <div><button type="button" className="btn btn--sm" onClick={() => setAuthors((l) => [...l, blankAuthor()])}>+ Add author</button></div>
      </fieldset>

      <RichText label="Abstract" required value={d.abstract} error={errors.abstract} maxWords={400} minHeight={160}
        hint="Italics for titles and species names, superscript and subscript are kept." onChange={(html) => set('abstract', html)} />
      <div className="grid-4">
        <Input className="span-2" label="Keywords" placeholder="Separate with commas" value={d.keywords} onChange={(e) => set('keywords', e.target.value)} />
        <Input label="First page" inputMode="numeric" value={d.page_start} error={errors.page_start} onChange={(e) => set('page_start', e.target.value)} />
        <Input label="Last page" inputMode="numeric" value={d.page_end} error={errors.page_end} onChange={(e) => set('page_end', e.target.value)} />
        <Input className="span-2" label="DOI (optional)" placeholder="10.xxxx/xxxxx" value={d.doi} error={errors.doi} onChange={(e) => set('doi', e.target.value)} />
        <Input className="span-2" label="Publication date" type="date" value={d.publication_date} onChange={(e) => set('publication_date', e.target.value)} />
      </div>

      <TextArea label="References" rows={6} value={d.references} error={errors.references} hint="One per line. Shown on the article’s page; numbers at the start are removed."
        onChange={(e) => set('references', e.target.value)} />

      <label className={`dropzone ${over ? 'is-over' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); pickFile(e.dataTransfer.files[0]) }}>
        <UploadIcon />
        {file
          ? <span><strong>{file.name}</strong> ({(file.size / 1024 / 1024).toFixed(1)} MB) — click to change</span>
          : article?.has_pdf
            ? <span><strong>PDF uploaded.</strong> Drag a new file here or browse to replace it (max 20 MB)</span>
            : <span><strong>Upload article PDF</strong> — drag here or browse (max 20 MB)</span>}
        <input type="file" accept="application/pdf" className="sr-only" onChange={(e) => pickFile(e.target.files?.[0])} />
      </label>
      {errors.file && <span className="field__error">{errors.file}</span>}
      {article && proof && <ProofPanel articleId={article.id} proof={proof} onChange={(p) => {
        setProof(p)
        qc.invalidateQueries({ queryKey: ['issue'] }); qc.invalidateQueries({ queryKey: ['article', article.id] })
      }} />}

      <div className="spread">
        {article && !published
          ? <button type="button" className="btn btn--danger" disabled={remove.isPending}
              onClick={() => { if (window.confirm(`Delete “${article.title}”?`)) remove.mutate() }}>Delete article</button>
          : <span />}
        <div className="form-actions">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          {!published && <button type="button" className="btn" disabled={save.isPending} onClick={() => save.mutate(true)}>Save as draft</button>}
          <button type="submit" className="btn btn--primary" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : article ? 'Save changes' : 'Add to issue'}
          </button>
        </div>
      </div>
    </form>
  )
}
