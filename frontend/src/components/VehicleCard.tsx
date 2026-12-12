import { formatCurrency, formatNumber } from '../format'
import type { Vehicle } from '../types'

interface VehicleCardProps {
  vehicle: Vehicle
  totalCost?: number
  onViewHistory: () => void
  onEdit: () => void
  onDelete: () => void
}

export function VehicleCard({
  vehicle,
  totalCost,
  onViewHistory,
  onEdit,
  onDelete,
}: VehicleCardProps) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:shadow-md">
      <div className="flex items-start justify-between gap-3">
        <div>
          <span className="inline-block rounded-md bg-slate-900 px-2 py-1 font-mono text-sm font-semibold tracking-wide text-white">
            {vehicle.plate}
          </span>
          <h3 className="mt-3 text-lg font-semibold text-slate-900">
            {vehicle.brand} {vehicle.model}
          </h3>
          <p className="text-sm text-slate-500">{vehicle.year} model</p>
        </div>
        <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
          {formatNumber(vehicle.mileage)} km
        </span>
      </div>
      {totalCost !== undefined && (
        <p className="mt-3 text-sm text-slate-500">
          Toplam bakım gideri:{' '}
          <span className="font-semibold text-slate-800">{formatCurrency(totalCost)}</span>
        </p>
      )}
      <div className="mt-5 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
        <button
          type="button"
          onClick={onViewHistory}
          className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
        >
          Bakım geçmişi
        </button>
        <button
          type="button"
          onClick={onEdit}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
        >
          Düzenle
        </button>
        <button
          type="button"
          onClick={onDelete}
          className="rounded-lg border border-rose-200 px-3 py-2 text-sm font-medium text-rose-600 transition hover:bg-rose-50"
        >
          Sil
        </button>
      </div>
    </div>
  )
}
