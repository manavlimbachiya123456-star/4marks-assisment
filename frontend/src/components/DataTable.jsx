import { rupees } from '../api.js'

const MONEY_COLUMNS = ['Billed', 'Paid', 'Pending', 'Amount', 'Amount due', 'Collected']

export default function DataTable({ columns, rows }) {
  if (!rows?.length) return null

  const format = (value, column) => {
    if (value === null) return '-'
    return MONEY_COLUMNS.includes(column) ? rupees(value) : value
  }

  return (
    <div className="max-h-72 overflow-auto rounded-lg border border-slate-200">
      <table className="w-full text-left text-sm">
        <thead className="sticky top-0 bg-slate-100">
          <tr>
            {columns.map((column) => (
              <th key={column} className="px-3 py-2 font-medium whitespace-nowrap">{column}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-t border-slate-100">
              {row.map((value, j) => (
                <td key={j} className="px-3 py-1.5 whitespace-nowrap tabular-nums">{format(value, columns[j])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
