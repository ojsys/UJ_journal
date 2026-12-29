import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api, get, post } from '../../api/client'
import { Input, Select, Skeleton, TextArea, initials, useToast } from '../../components/ui'
import RichText from '../../components/RichText'
import { useTitle } from '../hooks'
import { useFormErrors } from './parts'
import type { ProfileData } from './types'

export default function ProfilePage() {
  useTitle('My profile')
  const qc = useQueryClient()
  const toast = useToast()
  const { data } = useQuery({ queryKey: ['me', 'profile'], queryFn: () => get<ProfileData>('/account/profile/') })
  const [d, setD] = useState<Omit<ProfileData, 'departments' | 'picture' | 'has_password' | 'google_linked'> | null>(null)
  const [pic, setPic] = useState<File | null>(null)
  useEffect(() => { if (data && !d) { const { departments: _a, picture: _b, has_password: _c, google_linked: _d, ...rest } = data; setD(rest) } }, [data, d])
  const { errors, onError } = useFormErrors()
  const save = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      Object.entries(d!).forEach(([k, v]) => fd.set(k, v == null ? '' : String(v)))
      if (pic) fd.set('picture', pic)
      return api<ProfileData>('/account/profile/', { method: 'PATCH', body: fd })
    },
    onSuccess: (p) => { qc.setQueryData(['me', 'profile'], p); qc.invalidateQueries({ queryKey: ['public', 'site'] }); setPic(null); toast('Profile saved') },
    onError,
  })
  if (!data || !d) return <div className="wrap section"><div className="card"><Skeleton lines={6} /></div></div>
  const set = (k: keyof typeof d) => (e: { target: { value: string } }) => setD({ ...d, [k]: e.target.value })
  return (
    <div className="wrap section stack" style={{ maxWidth: 820, gap: 24 }}>
      <h1>My profile</h1>
      <form className="card stack" onSubmit={(e) => { e.preventDefault(); save.mutate() }} noValidate>
        <div className="row" style={{ gap: 16 }}>
          {data.picture || pic ? <img src={pic ? URL.createObjectURL(pic) : data.picture!} alt="" className="person__photo" style={{ width: 64, height: 64 }} />
            : <span className="person__photo" style={{ width: 64, height: 64 }}>{initials(`${d.first_name} ${d.last_name}`)}</span>}
          <label className="small">Photo (optional, up to 2 MB)<br /><input type="file" accept="image/*" onChange={(e) => setPic(e.target.files?.[0] ?? null)} /></label>
          {errors.picture && <span className="field__error">{errors.picture}</span>}
        </div>
        <div className="grid-2">
          <Input label="First name" value={d.first_name} error={errors.first_name} onChange={set('first_name')} />
          <Input label="Last name" value={d.last_name} error={errors.last_name} onChange={set('last_name')} />
        </div>
        <Input label="Email" type="email" value={d.email} error={errors.email} onChange={set('email')} hint="You sign in with this and we email you here." />
        <div className="grid-2">
          <Input label="Institution" value={d.affiliation} onChange={set('affiliation')} />
          <Select label="Department" value={d.department ?? ''} onChange={set('department')}>
            <option value="">Not listed</option>
            {data.departments.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </Select>
        </div>
        <TextArea label="Areas of expertise" rows={2} value={d.expertise_areas} onChange={set('expertise_areas')} hint="Helps editors match you to manuscripts if you review." />
        <RichText label="Short bio" value={d.bio} onChange={(bio) => setD((x) => x && { ...x, bio })} minHeight={120} maxWords={250} />
        <div><button className="btn btn--primary" type="submit" disabled={save.isPending}>Save profile</button></div>
      </form>
      {data.google_linked && <p className="small muted">Your Google account is connected, so you can use “Continue with Google” to sign in.</p>}
      {data.has_password ? <PasswordForm /> : (
        <section className="card stack"><h2 style={{ fontSize: 18 }}>Password</h2>
          <p className="small">You haven’t set a password. To add one, <Link to="/password-reset/">ask for a link by email</Link>.</p></section>
      )}
    </div>
  )
}

function PasswordForm() {
  const toast = useToast()
  const [d, setD] = useState({ old_password: '', new_password: '' })
  const { errors, setErrors, onError } = useFormErrors()
  const m = useMutation({
    mutationFn: () => post('/account/password/', d),
    onSuccess: () => { toast('Password changed'); setD({ old_password: '', new_password: '' }); setErrors({}) }, onError,
  })
  return (
    <form className="card stack" onSubmit={(e) => { e.preventDefault(); m.mutate() }} noValidate>
      <h2 style={{ fontSize: 18 }}>Change password</h2>
      <div className="grid-2">
        <Input label="Current password" type="password" autoComplete="current-password" value={d.old_password} error={errors.old_password} onChange={(e) => setD({ ...d, old_password: e.target.value })} />
        <Input label="New password" type="password" autoComplete="new-password" value={d.new_password} error={errors.new_password} onChange={(e) => setD({ ...d, new_password: e.target.value })} />
      </div>
      <div><button className="btn" type="submit" disabled={m.isPending || !d.old_password || !d.new_password}>Change password</button></div>
    </form>
  )
}
