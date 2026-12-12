import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { EmptyState } from '../components/EmptyState'
import { MonthlyCostChart } from '../components/MonthlyCostChart'
import { StatCard } from '../components/StatCard'
import { formatCurrency, formatDate, formatNumber } from '../format'
import type {
  Dashboard as DashboardData,
  DueMaintenance,
  DueStatus,
  MonthlyCostReport,
  VehicleCostSummary,
} from '../types'

interface DashboardProps {
  onOpenVehicle: (vehicleId: number, maintenanceId: number) => void
  onAddVehicle: () => void
}

interface DueItemProps {
  item: DueMaintenance
  status: DueStatus
  onOpen: () => void
}

function DueItem({ item, status, onOpen }: DueItemProps) {
  const isOverdue = status === 'overdue'
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label={`${item.plate} plakalı aracın ${item.type} kaydını aç`}
      className="flex w-full flex-col gap-2 rounded-xl border border-slate-200 bg-white p-4 text-left transition hover:border-indigo-300 hover:shadow-sm sm:flex-row sm:items-center sm:justify-between"
    >
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm font-semibold text-slate-900">
            {item.plate}
          </span>
          <span className="text-sm text-slate-500">{item.vehicle_name}</span>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          {item.type} · {formatDate(item.last_date)} · {formatNumber(item.last_mileage)} km
        </p>
      </div>
      <div className="sm:text-right">
        <span
          className={`inline-block rounded-full px-2 py-0.5 text-xs font-semibold ${
            isOverdue
              ? 'bg-rose-100 text-rose-700'
              : 'bg-amber-100 text-amber-700'
          }`}
        >
          {isOverdue ? 'Gecikmiş' : 'Yaklaşan'}
        </span>
        <p className="mt-1 text-xs text-slate-500">{item.reason}</p>
        <p className="mt-1 text-xs font-medium text-indigo-600">Bakım kayıtlarını aç →</p>
      </div>
    </button>
  )
}

function DueSection({
  title,
  items,
  status,
  emptyText,
  onOpenVehicle,
}: {
  title: string
  items: DueMaintenance[]
  status: DueStatus
  emptyText: string
  onOpenVehicle: (vehicleId: number, maintenanceId: number) => void
}) {
  return (
    <section className="mt-6">
      <div className="mb-3 flex items-center gap-2">
        <span
          className={`h-2.5 w-2.5 rounded-full ${
            status === 'overdue' ? 'bg-rose-500' : 'bg-amber-500'
          }`}
        />
        <h2 className="text-base font-semibold text-slate-900">{title}</h2>
        <span
          className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
            status === 'overdue'
              ? 'bg-rose-100 text-rose-700'
              : 'bg-amber-100 text-amber-700'
          }`}
        >
          {items.length}
        </span>
      </div>
      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">
          {emptyText}
        </div>
      ) : (
        <div className="space-y-2">
          {items.map((item) => (
            <DueItem
              key={item.maintenance_id}
              item={item}
              status={status}
              onOpen={() => onOpenVehicle(item.vehicle_id, item.maintenance_id)}
            />
          ))}
        </div>
      )}
    </section>
  )
}

export function Dashboard({ onOpenVehicle, onAddVehicle }: DashboardProps) {
  const [data, setData] = useState<DashboardData | null>(null)
  const [monthly, setMonthly] = useState<MonthlyCostReport | null>(null)
  const [vehicleCosts, setVehicleCosts] = useState<VehicleCostSummary[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const load = useCallback(() => {
    setLoading(true)
    Promise.all([api.getDashboard(), api.getMonthlyCosts(), api.getVehicleCosts()])
      .then(([result, monthlyResult, costResult]) => {
        setData(result)
        setMonthly(monthlyResult)
        setVehicleCosts(costResult)
        setError('')
      })
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : 'İstatistikler yüklenemedi.'),
      )
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    load()
  }, [load])

  return (
    <div>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">Panel</h2>
          <p className="text-sm text-slate-500">Filonun bakım durumu genel görünümü</p>
        </div>
        <button
          type="button"
          onClick={load}
          className="self-start rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
        >
          Yenile
        </button>
      </div>

      {error && (
        <div className="mt-4 flex items-center justify-between gap-3 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">
          <span>{error}</span>
          <button type="button" onClick={load} className="font-semibold underline">
            Tekrar dene
          </button>
        </div>
      )}

      {loading && !data ? (
        <p className="mt-6 text-sm text-slate-500">Yükleniyor...</p>
      ) : data ? (
        data.total_vehicles === 0 ? (
          <EmptyState
            hero
            title="AutoCare'a hoş geldiniz"
            description="Henüz kayıtlı aracınız yok. İlk aracınızı ekleyin; bakım geçmişinizi, maliyetlerinizi ve yaklaşan bakımları tek ekrandan takip edin."
            actionLabel="+ İlk aracı ekle"
            onAction={onAddVehicle}
          >
            <ul className="space-y-2 text-sm text-slate-600">
              <li className="flex gap-2">
                <span className="font-semibold text-indigo-600">1.</span> Aracınızı ve kilometresini kaydedin
              </li>
              <li className="flex gap-2">
                <span className="font-semibold text-indigo-600">2.</span> Bakım kayıtlarınızı ekleyin
              </li>
              <li className="flex gap-2">
                <span className="font-semibold text-indigo-600">3.</span> Gecikmiş ve yaklaşan bakımları panelde görün
              </li>
            </ul>
          </EmptyState>
        ) : (
          <>
            <div className="mt-6 grid gap-4 sm:grid-cols-3">
              <StatCard
                label="Toplam Araç"
                value={formatNumber(data.total_vehicles)}
                hint="Kayıtlı araç sayısı"
                accent="indigo"
              />
              <StatCard
                label="Toplam Bakım"
                value={formatNumber(data.total_maintenances)}
                hint="Kayıtlı bakım sayısı"
                accent="emerald"
              />
              <StatCard
                label="Toplam Maliyet"
                value={formatCurrency(data.total_cost)}
                hint="Tüm araçların toplam bakım gideri"
                accent="amber"
              />
            </div>

            {data.no_history > 0 && (
              <p className="mt-4 rounded-lg bg-slate-200/60 px-3 py-2 text-xs text-slate-600">
                {formatNumber(data.no_history)} aracın henüz bakım kaydı yok.
              </p>
            )}

            {vehicleCosts.length > 0 && (
              <section className="mt-6 rounded-2xl border border-slate-200 bg-white shadow-sm">
                <div className="border-b border-slate-100 px-4 py-4 sm:px-6">
                  <h2 className="text-base font-semibold text-slate-900">
                    Araç bazında bakım gideri
                  </h2>
                  <p className="text-xs text-slate-500">
                    Tüm bakım kayıtları üzerinden hesaplanır
                  </p>
                </div>
                <div className="divide-y divide-slate-100">
                  {vehicleCosts.map((row) => (
                    <div
                      key={row.vehicle_id}
                      className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 sm:px-6"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-semibold text-slate-900">
                          {row.plate}
                        </span>
                        <span className="text-xs text-slate-500">
                          {formatNumber(row.maintenance_count)} bakım kaydı
                        </span>
                      </div>
                      <span className="font-semibold text-slate-900">
                        {formatCurrency(row.total_cost)}
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {monthly && <MonthlyCostChart months={monthly.months} />}

            <DueSection
              title="Gecikmiş Bakımlar"
              items={data.overdue}
              status="overdue"
              emptyText="Gecikmiş bakım bulunmuyor."
              onOpenVehicle={onOpenVehicle}
            />
            <DueSection
              title="Yaklaşan Bakımlar"
              items={data.upcoming}
              status="upcoming"
              emptyText="Yaklaşan bakım bulunmuyor."
              onOpenVehicle={onOpenVehicle}
            />
          </>
        )
      ) : null}
    </div>
  )
}
