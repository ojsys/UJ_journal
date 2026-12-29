import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { ApiError, api } from '../api/client'
import type { ProofState } from '../api/types'
import { TextArea, formatDate, useToast } from './ui'

const PILL = { sent: 'amber', approved: 'green', changes: 'red' } as const

/** Editors: send the typeset PDF to the author and follow their answer. */
export default function ProofPanel({ articleId, proof, onChange }: { articleId: number; proof: ProofState; onChange: (p: ProofState) => void }) {
  const toast = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [note, setNote] = useState('')
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  const url = `/articles/${articleId}/proof/`
  const onError = (e: Error) => setError(e instanceof ApiError ? e.fieldErrors.file ?? e.message : e.message)
  const send = useMutation({
    mutationFn: () => { const fd = new FormData(); fd.set('file', file!); fd.set('note', note); return api<ProofState & { email_sent: boolean }>(url, { method: 'POST', body: fd }) },
    onSuccess: ({ email_sent, ...p }) => {
      toast(email_sent ? 'Proof sent to the author' : 'Proof saved, but the email couldn’t be sent', email_sent ? undefined : 'error')
      setOpen(false); setFile(null); setNote(''); setError(''); onChange(p)
    }, onError,
  })
  const withdraw = useMutation({
    mutationFn: () => api<ProofState>(url, { method: 'DELETE' }),
    onSuccess: (p) => { toast('Proof withdrawn'); setError(''); onChange(p) }, onError,
  })
  const p = proof.latest
  if (!p && !proof.can_send) return null
  return (
    <div className="stack" style={{ gap: 8, borderTop: '1px solid var(--divider)', paddingTop: 10 }}>
      <div className="spread"><strong className="small">Author’s proof</strong>
        {p && <span className={`pill pill--${PILL[p.status]}`}>{p.status_label}</span>}</div>
      {p && <div className="small muted"><a href={p.url} target="_blank" rel="noreferrer">Open the proof</a> · sent {formatDate(p.sent_at)}{p.responded_at && ` · answered ${formatDate(p.responded_at)}`}</div>}
      {p?.author_note && <blockquote className="small" style={{ margin: 0, padding: '8px 12px', background: 'var(--surface-2)', borderRadius: 8, whiteSpace: 'pre-wrap' }}>{p.author_note}</blockquote>}
      {!p && <span className="small muted">Send the typeset PDF for the author to check. Once approved, it becomes the article’s PDF.</span>}
      {proof.can_send && !open && (
        <div className="row" style={{ gap: 8 }}>
          <button type="button" className="btn btn--sm" onClick={() => setOpen(true)}>{p ? 'Send a new proof' : 'Send proof to author'}</button>
          {p && p.status !== 'approved' && <button type="button" className="btn btn--link btn--sm" disabled={withdraw.isPending}
            onClick={() => { if (window.confirm('Withdraw this proof? The issue can then be published without the author’s answer, unless Site settings require one.')) withdraw.mutate() }}>Withdraw</button>}
        </div>
      )}
      {open && (
        <div className="stack" style={{ gap: 10 }}>
          <label className="field"><span>Proof (PDF, up to 20 MB)</span>
            <input type="file" accept="application/pdf" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setError('') }} /></label>
          <TextArea label="Note to the author (optional)" rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
          <div className="row" style={{ gap: 8 }}>
            <button type="button" className="btn btn--primary btn--sm" disabled={!file || send.isPending} onClick={() => send.mutate()}>{send.isPending ? 'Sending…' : 'Send to author'}</button>
            <button type="button" className="btn btn--sm" onClick={() => setOpen(false)}>Cancel</button>
          </div>
        </div>
      )}
      {error && <span className="field__error" role="alert">{error}</span>}
    </div>
  )
}
