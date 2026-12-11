import { useEffect, useState } from 'react'
import { api, rupees } from '../api.js'
import DataTable from '../components/DataTable.jsx'

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api('/dashboard').then(setData).catch((e) => setError(e.message))
  }, [])

  if (error) return <p role="alert" className="p-6 text-red-600">{error}</p>
  if (!data) return <p className="p-6 text-slate-500">Loading dashboard...</p>

  const cards = [
    ['Students', data.students],
    ['Batches', data.batches],
    [`Collected, ${data.month}`, rupees(data.collected)],
    ['Pending fees', rupees(data.pending)],
    ['Overdue fees', rupees(data.overdue)],
    [`Attendance, ${data.month}`, data.attendance === null ? 'No data' : `${data.attendance}%`],
  ]

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        {cards.map(([label, value]) => (
          <div key={label} className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="mt-1 text-xl font-semibold md:text-2xl">{value}</p>
          </div>
        ))}
      </div>
      <section className="space-y-2">
        <h2 className="font-medium">Highest pending balances</h2>
        <div className="bg-white"><DataTable {...data.top_pending} /></div>
      </section>
      <section className="space-y-2">
        <h2 className="font-medium">Attendance by batch, {data.month}</h2>
        <div className="bg-white"><DataTable {...data.batch_attendance} /></div>
      </section>
    </div>
  )
}
