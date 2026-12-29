import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { ErrorNote, Input } from '../../components/ui'
import { formatLongDate, pub, useTitle } from '../hooks'

type Check = { valid: false } | { valid: true; code: string; reviewer: string; journal: string; reviewed_on: string }

export default function VerifyCertificatePage() {
  useTitle('Verify a reviewer certificate')
  const [params, setParams] = useSearchParams()
  const code = params.get('code') ?? ''
  const [typed, setTyped] = useState(code)
  useEffect(() => setTyped(code), [code])
  const { data, error, isFetching } = useQuery({
    queryKey: ['public', 'certificate', code], enabled: !!code,
    queryFn: () => pub<Check>(`certificates/?code=${encodeURIComponent(code)}`),
  })
  return (
    <div className="wrap section stack" style={{ maxWidth: 640, gap: 20 }}>
      <div>
        <h1>Verify a reviewer certificate</h1>
        <p className="muted" style={{ marginTop: 8 }}>Our journals give reviewers a certificate for each review they complete. Enter its code to check that it’s genuine.</p>
      </div>
      <form className="card stack" onSubmit={(e) => { e.preventDefault(); if (typed.trim()) setParams({ code: typed.trim() }) }}>
        <Input label="Certificate code" value={typed} placeholder="K7QM-2R9D" autoComplete="off" spellCheck={false}
          hint="Eight letters and numbers, printed at the bottom of the certificate." onChange={(e) => setTyped(e.target.value)} />
        <div><button className="btn btn--primary" type="submit" disabled={!typed.trim() || isFetching}>Check certificate</button></div>
      </form>
      <ErrorNote error={error} />
      <div role="status">
        {data?.valid && (
          <div className="notice notice--green stack" style={{ gap: 6 }}>
            <strong>This certificate is genuine</strong>
            <span>{data.reviewer} completed a peer review for {data.journal} on {formatLongDate(data.reviewed_on)}.</span>
            <span className="small muted mono">{data.code}</span>
          </div>
        )}
        {data && !data.valid && (
          <div className="notice"><strong>No certificate has this code</strong>
            <p style={{ marginTop: 4 }}>Check it against the certificate. Codes never use the letters I, L or O, or the digits 0 and 1.</p></div>
        )}
      </div>
    </div>
  )
}
