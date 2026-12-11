import { useEffect, useState } from 'react'
import { api, clearToken, getToken } from './api.js'
import Chat from './pages/Chat.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Login from './pages/Login.jsx'

export default function App() {
  const [user, setUser] = useState(null)
  const [loggedIn, setLoggedIn] = useState(Boolean(getToken()))
  const [page, setPage] = useState('dashboard')
  const [error, setError] = useState('')
  // Chat lives here so it survives switching tabs, and is wiped on logout
  const [messages, setMessages] = useState([])

  function logout() {
    clearToken()
    setLoggedIn(false)
    setUser(null)
    setMessages([])
    setPage('dashboard')
    setError('')
  }

  useEffect(() => {
    window.addEventListener('logout', logout)
    return () => window.removeEventListener('logout', logout)
  }, [])

  useEffect(() => {
    if (loggedIn) api('/me').then(setUser).catch((e) => setError(e.message))
  }, [loggedIn])

  if (!loggedIn) return <Login onLogin={() => setLoggedIn(true)} />
  if (!user) {
    return (
      <div className="p-8 text-center text-slate-500">
        <p>{error || 'Loading...'}</p>
        {error && <button onClick={logout} className="mt-3 text-indigo-600 underline">Back to login</button>}
      </div>
    )
  }

  const tab = (name, label) => (
    <button
      onClick={() => setPage(name)}
      className={`rounded-md px-3 py-1.5 text-sm font-medium ${page === name ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}
    >
      {label}
    </button>
  )

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-3">
        <div className="mr-auto">
          <h1 className="font-semibold">EduQuery AI</h1>
          <p className="text-xs text-slate-500">{user.institute} · data as of {user.today}</p>
        </div>
        <nav className="flex gap-1">
          {tab('dashboard', 'Dashboard')}
          {tab('chat', 'Ask your CRM')}
        </nav>
        <button onClick={logout} className="text-sm text-slate-500 hover:text-red-600">Logout</button>
      </header>
      {user.planner === 'offline' && (
        <p className="bg-amber-50 px-4 py-1.5 text-center text-xs text-amber-800">
          Offline mode: using the simple rule-based planner. Add a Gemini API key for natural phrasing.
        </p>
      )}
      <main className="min-h-0 flex-1 overflow-y-auto">
        {page === 'dashboard' ? <Dashboard /> : <Chat messages={messages} setMessages={setMessages} />}
      </main>
    </div>
  )
}
