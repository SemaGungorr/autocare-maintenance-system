interface StatCardProps {
  label: string
  value: string
  hint: string
  accent: 'indigo' | 'emerald' | 'amber'
}

const accents: Record<StatCardProps['accent'], string> = {
  indigo: 'border-t-indigo-500 text-indigo-600',
  emerald: 'border-t-emerald-500 text-emerald-600',
  amber: 'border-t-amber-500 text-amber-600',
}

export function StatCard({ label, value, hint, accent }: StatCardProps) {
  return (
    <div className={`rounded-xl border border-slate-200 border-t-4 bg-white p-5 shadow-sm ${accents[accent]}`}>
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
        {label}
      </p>
      <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900">{value}</p>
      <p className="mt-1 text-xs text-slate-400">{hint}</p>
    </div>
  )
}
