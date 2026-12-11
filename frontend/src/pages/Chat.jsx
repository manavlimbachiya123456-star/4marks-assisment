import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import DataTable from '../components/DataTable.jsx'

const SUGGESTIONS = [
  'How much fee is pending?',
  'Show overdue fees',
  'Who has not paid this month?',
  'Compare revenue of July and August',
  'Students with attendance below 75% in August',
  'Who was absent today?',
  'Show payment history of R007',
  'Is mahine kitni fees collect hui?',
]

export default function Chat({ messages, setMessages }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const bottom = useRef(null)

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, busy])

  async function send(question) {
    question = question.trim()
    if (!question || busy) return

    // If the assistant just asked for clarification, send the earlier question too
    const last = messages.at(-1)
    const context = last?.status === 'clarify' ? last.asked : undefined
    const asked = context ? `${context} - ${question}`.slice(0, 500) : question

    setMessages((old) => [...old, { role: 'user', answer: question }])
    setText('')
    setBusy(true)
    try {
      const reply = await api('/chat', { question, context })
      setMessages((old) => [...old, { role: 'assistant', asked, ...reply }])
    } catch (e) {
      setMessages((old) => [...old, { role: 'assistant', status: 'error', answer: e.message }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto flex h-full max-w-3xl flex-col">
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {messages.length === 0 && (
          <p className="pt-8 text-center text-slate-500">Ask about fees, payments, attendance or students.</p>
        )}
        {messages.map((message, i) =>
          message.role === 'user' ? (
            <div key={i} className="ml-auto w-fit max-w-[85%] rounded-2xl bg-indigo-600 px-4 py-2 text-white">
              {message.answer}
            </div>
          ) : (
            <div
              key={i}
              className={`space-y-3 rounded-2xl border bg-white p-4 ${message.status === 'error' || message.status === 'refused' ? 'border-red-200 text-red-700' : 'border-slate-200'}`}
            >
              <p>{message.answer}</p>
              <DataTable columns={message.columns} rows={message.rows} />
            </div>
          ),
        )}
        {busy && <p className="animate-pulse text-sm text-slate-500">Checking your data...</p>}
        <div ref={bottom} />
      </div>

      <div className="border-t border-slate-200 p-3">
        <div className="mb-2 flex gap-2 overflow-x-auto pb-1">
          {SUGGESTIONS.map((suggestion) => (
            <button
              key={suggestion}
              onClick={() => send(suggestion)}
              disabled={busy}
              className="shrink-0 rounded-full border border-slate-300 bg-white px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-50"
            >
              {suggestion}
            </button>
          ))}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); send(text) }} className="flex gap-2">
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            aria-label="Your question"
            placeholder="Ask in English, Hindi or Hinglish"
            className="min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-4 py-2 focus:border-indigo-500 focus:outline-none"
          />
          <button disabled={busy || !text.trim()} className="rounded-xl bg-indigo-600 px-5 py-2 font-medium text-white disabled:opacity-50">
            Send
          </button>
        </form>
      </div>
    </div>
  )
}
