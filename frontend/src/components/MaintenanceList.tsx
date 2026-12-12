import { formatCurrency, formatDate, formatNumber } from '../format'
import type { Maintenance } from '../types'

interface MaintenanceListProps {
  items: Maintenance[]
  onEdit: (item: Maintenance) => void
  onDelete: (item: Maintenance) => void
  emptyText?: string
  highlightId?: number | null
}

export function MaintenanceList({
  items,
  onEdit,
  onDelete,
  emptyText = 'Bu araç için henüz bakım kaydı yok.',
  highlightId = null,
}: MaintenanceListProps) {
  if (items.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-slate-300 px-4 py-8 text-center text-sm text-slate-500">
        {emptyText}
      </div>
    )
  }

  return (
    <div className="space-y-2">
      {items.map((item) => (
        <div
          key={item.id}
          className={`grid grid-cols-2 gap-3 rounded-xl border bg-white p-3 sm:grid-cols-5 ${
            highlightId === item.id
              ? 'border-indigo-400 ring-2 ring-indigo-100'
              : 'border-slate-200'
          }`}
        >
          <div>
            <p className="text-xs text-slate-500">Tarih</p>
            <p className="text-sm font-medium text-slate-800">
              {formatDate(item.date)}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500">Bakım türü</p>
            <p className="text-sm font-medium text-slate-800">{item.type}</p>
          </div>
          <div>
            <p className="text-xs text-slate-500">Kilometre</p>
            <p className="text-sm font-medium text-slate-800">
              {formatNumber(item.mileage)} km
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500">Maliyet</p>
            <p className="text-sm font-medium text-slate-800">
              {formatCurrency(item.cost)}
            </p>
          </div>
          <div className="col-span-2 flex items-end gap-2 sm:col-span-1 sm:justify-end">
            {highlightId === item.id && (
              <span className="self-end rounded-full bg-indigo-50 px-2 py-1 text-xs font-medium text-indigo-700">
                Seçili
              </span>
            )}
            <button
              type="button"
              onClick={() => onEdit(item)}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
            >
              Düzenle
            </button>
            <button
              type="button"
              onClick={() => onDelete(item)}
              className="rounded-lg border border-rose-200 px-2 py-1.5 text-xs font-medium text-rose-600 transition hover:bg-rose-50"
            >
              Sil
            </button>
          </div>
        </div>
      ))}
    </div>
  )
}
