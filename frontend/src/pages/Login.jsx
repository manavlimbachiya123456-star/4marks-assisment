import { useState } from 'react'
import { api, setToken } from '../api.js'

// These are the public demo accounts created by the seed script
const DEMOS = [
  { label: 'Bright Future Academy', email: 'owner@brightfuture.demo' },
  { label: 'Success Point Classes', email: 'owner@successpoint.demo' },
]

export default function Login({ onLogin }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = await api('/login', { email, password })
      setToken(data.access_token)
      onLogin()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  const input = 'w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-indigo-500 focus:outline-none'

  return (
    <div className="flex min-h-dvh items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div>
          <h1 className="text-2xl font-semibold">EduQuery AI</h1>
          <p className="text-sm text-slate-500">Ask your coaching CRM in plain language</p>
        </div>
        <label className="block text-sm">
          Email
          <input className={input} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="block text-sm">
          Password
          <input className={input} type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        <button disabled={busy} className="w-full rounded-lg bg-indigo-600 py-2 font-medium text-white disabled:opacity-50">
          {busy ? 'Signing in...' : 'Sign in'}
        </button>
        <div className="space-y-2 border-t border-slate-100 pt-3">
          <p className="text-xs text-slate-500">Demo accounts (password: Demo@123)</p>
          {DEMOS.map((demo) => (
            <button
              key={demo.email}
              type="button"
              onClick={() => { setEmail(demo.email); setPassword('Demo@123') }}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-sm hover:bg-slate-50"
            >
              {demo.label}
              <span className="block text-xs text-slate-500">{demo.email}</span>
            </button>
          ))}
        </div>
      </form>
    </div>
  )
}
