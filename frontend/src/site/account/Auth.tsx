import { useState, type FormEvent } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router'
import { useMutation, useQuery } from '@tanstack/react-query'
import { get, post } from '../../api/client'
import { Input, Select, Skeleton } from '../../components/ui'
import { useTitle } from '../hooks'
import { AuthCard, go, useFormErrors } from './parts'

export function LoginPage() {
  useTitle('Sign in')
  const [params] = useSearchParams()
  const next = params.get('next') ?? ''
  const [d, setD] = useState({ email: '', password: '', remember: true })
  const { errors, onError } = useFormErrors()
  const m = useMutation({
    mutationFn: () => post<{ redirect: string }>('/auth/login/', { ...d, next }),
    onSuccess: (r) => go(r.redirect), onError,
  })
  const submit = (e: FormEvent) => { e.preventDefault(); m.mutate() }
  return (
    <AuthCard title="Sign in" intro="To submit a manuscript, follow its progress or review."
      foot={<>New here? <Link to={`/register/${next ? `?next=${encodeURIComponent(next)}` : ''}`}>Create an account</Link></>}>
      <form className="stack" onSubmit={submit} noValidate>
        {errors.detail && <div className="alert alert--error" role="alert">{errors.detail}</div>}
        <Input label="Email" type="email" autoComplete="email" required value={d.email} onChange={(e) => setD({ ...d, email: e.target.value })} />
        <Input label="Password" type="password" autoComplete="current-password" required value={d.password} onChange={(e) => setD({ ...d, password: e.target.value })} />
        <div className="spread">
          <label className="check small"><input type="checkbox" checked={d.remember} onChange={(e) => setD({ ...d, remember: e.target.checked })} /> Keep me signed in</label>
          <Link className="small" to="/password-reset/">Forgot your password?</Link>
        </div>
        <button className="btn btn--primary" type="submit" disabled={m.isPending}>{m.isPending ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </AuthCard>
  )
}

export function RegisterPage() {
  useTitle('Create an account')
  const [params] = useSearchParams()
  const { data } = useQuery({ queryKey: ['register-options'], queryFn: () => get<{ departments: { id: number; name: string }[] }>('/auth/register/') })
  const [d, setD] = useState({ first_name: '', last_name: '', email: '', password: '', department: '' })
  const { errors, onError } = useFormErrors()
  const set = (k: keyof typeof d) => (e: { target: { value: string } }) => setD({ ...d, [k]: e.target.value })
  const m = useMutation({
    mutationFn: () => post<{ redirect: string }>('/auth/register/', { ...d, next: params.get('next') ?? '' }),
    onSuccess: (r) => go(r.redirect), onError,
  })
  return (
    <AuthCard title="Create an account" intro="Free. You’ll use it to submit manuscripts and follow them through review."
      foot={<>Already registered? <Link to="/login/">Sign in</Link></>}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
        <div className="grid-2">
          <Input label="First name" autoComplete="given-name" required value={d.first_name} error={errors.first_name} onChange={set('first_name')} />
          <Input label="Last name" autoComplete="family-name" required value={d.last_name} error={errors.last_name} onChange={set('last_name')} />
        </div>
        <Input label="Email" type="email" autoComplete="email" required value={d.email} error={errors.email} onChange={set('email')} />
        <Input label="Password" type="password" autoComplete="new-password" required value={d.password} error={errors.password}
          hint="At least 8 characters; not only numbers, and not too close to your name or email." onChange={set('password')} />
        <Select label="Department (optional)" value={d.department} error={errors.department} onChange={set('department')}>
          <option value="">Not at the University of Jos / not listed</option>
          {data?.departments.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
        </Select>
        <button className="btn btn--primary" type="submit" disabled={m.isPending}>{m.isPending ? 'Creating…' : 'Create account'}</button>
      </form>
    </AuthCard>
  )
}

export function PasswordResetPage() {
  useTitle('Reset your password')
  const { pathname } = useLocation()
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(pathname.startsWith('/password-reset/done'))
  const { errors, onError } = useFormErrors()
  const m = useMutation({ mutationFn: () => post('/auth/password-reset/', { email }), onSuccess: () => setSent(true), onError })
  if (sent) {
    return (
      <AuthCard title="Check your email" foot={<Link to="/login/">Back to sign in</Link>}>
        <p>If {email ? <strong>{email}</strong> : 'that address'} has an account, we’ve sent a link to choose a new password. It may take a few minutes; check your spam folder too.</p>
      </AuthCard>
    )
  }
  return (
    <AuthCard title="Reset your password" intro="Enter your account’s email and we’ll send you a link to choose a new password."
      foot={<Link to="/login/">Back to sign in</Link>}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
        <Input label="Email" type="email" autoComplete="email" required value={email} error={errors.email} onChange={(e) => setEmail(e.target.value)} />
        <button className="btn btn--primary" type="submit" disabled={m.isPending}>Send reset link</button>
      </form>
    </AuthCard>
  )
}

export function PasswordResetConfirmPage() {
  useTitle('Choose a new password')
  const { uid = '', token = '' } = useParams()
  const { pathname } = useLocation()
  const done = pathname.startsWith('/password-reset-complete')
  const { data, isLoading } = useQuery({
    queryKey: ['reset', uid, token], enabled: !done,
    queryFn: () => get<{ valid: boolean }>(`/auth/password-reset/${uid}/${token}/`),
  })
  const [pw, setPw] = useState('')
  const { errors, onError } = useFormErrors()
  const m = useMutation({ mutationFn: () => post<{ redirect: string }>(`/auth/password-reset/${uid}/${token}/`, { password: pw }), onSuccess: (r) => go(r.redirect), onError })
  if (done) return <AuthCard title="Password changed"><Link className="btn btn--primary" to="/login/">Sign in</Link></AuthCard>
  if (isLoading) return <AuthCard title="Choose a new password"><Skeleton lines={2} /></AuthCard>
  if (!data?.valid) {
    return (
      <AuthCard title="This link has expired">
        <p>Reset links work once and expire after a few days.</p>
        <Link className="btn btn--primary" to="/password-reset/">Send a new link</Link>
      </AuthCard>
    )
  }
  return (
    <AuthCard title="Choose a new password">
      <form className="stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
        <Input label="New password" type="password" autoComplete="new-password" required value={pw} error={errors.password}
          hint="At least 8 characters; not only numbers." onChange={(e) => setPw(e.target.value)} />
        <button className="btn btn--primary" type="submit" disabled={m.isPending}>Save and sign in</button>
      </form>
    </AuthCard>
  )
}
