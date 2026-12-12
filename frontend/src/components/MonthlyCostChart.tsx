import { formatCurrency, monthLabel } from '../format'
import type { MonthlyCost } from '../types'

interface MonthlyCostChartProps {
  months: MonthlyCost[]
}

/** Bağımlılıksız, esnek genişlikli aylık gider grafiği. */
export function MonthlyCostChart({ months }: MonthlyCostChartProps) {
  const max = Math.max(...months.map((item) => item.total_cost), 1)
  const total = months.reduce((sum, item) => sum + item.total_cost, 0)

  return (
    <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Aylık bakım harcamaları</h2>
          <p className="text-xs text-slate-500">Son 12 ay · toplam {formatCurrency(total)}</p>
        </div>
        <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
          En yüksek {formatCurrency(max)}
        </span>
      </div>

      <div className="mt-5">
        <div className="flex h-44 items-stretch gap-1 border-b border-slate-200 sm:h-52 sm:gap-2">
          {months.map((item) => {
            const ratio = item.total_cost / max
            return (
              <div
                key={item.month}
                className="flex h-full min-w-0 flex-1 items-end"
                title={`${monthLabel(item.month, false)}: ${formatCurrency(item.total_cost)}`}
                aria-label={`${monthLabel(item.month, false)}: ${formatCurrency(item.total_cost)}`}
              >
                <div
                  className={`w-full rounded-t-md transition-all ${
                    item.total_cost > 0
                      ? 'bg-gradient-to-t from-indigo-600 to-indigo-400 hover:from-indigo-700'
                      : 'bg-slate-100'
                  }`}
                  style={{ height: item.total_cost > 0 ? `${Math.max(ratio * 100, 3)}%` : '2px' }}
                />
              </div>
            )
          })}
        </div>
        <div className="mt-2 flex gap-1 sm:gap-2">
          {months.map((item) => (
            <span
              key={item.month}
              className="min-w-0 flex-1 truncate text-center text-[9px] text-slate-500 sm:text-xs"
            >
              {monthLabel(item.month)}
            </span>
          ))}
        </div>
      </div>

      <p className="mt-4 text-xs text-slate-400">
        Harcama yapılmayan aylar çubuksuz gösterilir. Tutarlar ₺ (Türk lirası) cinsindendir.
      </p>
    </section>
  )
}
