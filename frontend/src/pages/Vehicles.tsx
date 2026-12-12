import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { EmptyState } from '../components/EmptyState'
import { MaintenanceForm } from '../components/MaintenanceForm'
import { MaintenanceList } from '../components/MaintenanceList'
import { Modal } from '../components/Modal'
import { VehicleCard } from '../components/VehicleCard'
import { VehicleForm } from '../components/VehicleForm'
import {
  emptyMaintenanceFilter,
  filterMaintenances,
  filterVehicles,
  hasMaintenanceFilters,
  hasVehicleFilters,
  type MaintenanceFilter,
} from '../filters'
import { formatCurrency, formatDate, formatNumber } from '../format'
import { useMaintenanceTypes } from '../hooks/useMaintenanceTypes'
import { downloadPdf } from '../pdf'
import { createVehicleReportPages } from '../report'
import type {
  Maintenance,
  MaintenanceInput,
  Vehicle,
  VehicleCostSummary,
  VehicleInput,
  VehicleReport,
} from '../types'

interface VehiclesProps {
  focusVehicleId: number | null
  focusMaintenanceId: number | null
  startAddVehicle: boolean
  onFocusHandled: () => void
}

export function Vehicles({
  focusVehicleId,
  focusMaintenanceId,
  startAddVehicle,
  onFocusHandled,
}: VehiclesProps) {
  const maintenanceTypes = useMaintenanceTypes()
  const [vehicles, setVehicles] = useState<Vehicle[]>([])
  const [vehicleCosts, setVehicleCosts] = useState<VehicleCostSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [search, setSearch] = useState('')
  const [vehicleFormOpen, setVehicleFormOpen] = useState(false)
  const [editing, setEditing] = useState<Vehicle | null>(null)
  const [selected, setSelected] = useState<Vehicle | null>(null)
  const [history, setHistory] = useState<Maintenance[]>([])
  const [report, setReport] = useState<VehicleReport | null>(null)
  const [historyLoading, setHistoryLoading] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [historyFilter, setHistoryFilter] = useState<MaintenanceFilter>(
    emptyMaintenanceFilter,
  )
  const [highlightedMaintenanceId, setHighlightedMaintenanceId] = useState<number | null>(
    null,
  )
  const [maintenanceFormOpen, setMaintenanceFormOpen] = useState(false)
  const [editingMaintenance, setEditingMaintenance] = useState<Maintenance | null>(null)

  const visibleVehicles = filterVehicles(vehicles, search)
  const visibleHistory = filterMaintenances(history, historyFilter)
  const costsByVehicle = new Map(
    vehicleCosts.map((row) => [row.vehicle_id, row.total_cost]),
  )
  const filterDescription = [
    historyFilter.type ? `Tür: ${historyFilter.type}` : '',
    historyFilter.from ? `Başlangıç: ${formatDate(historyFilter.from)}` : '',
    historyFilter.to ? `Bitiş: ${formatDate(historyFilter.to)}` : '',
  ]
    .filter(Boolean)
    .join(' · ')
  const historyTypes = Array.from(
    new Set([...maintenanceTypes, ...history.map((item) => item.type)]),
  )

  const loadVehicles = useCallback(async () => {
    setLoading(true)
    try {
      const [list, costs] = await Promise.all([
        api.getVehicles(),
        api.getVehicleCosts(),
      ])
      setVehicles(list)
      setVehicleCosts(costs)
      setError('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Araçlar yüklenemedi.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadVehicles()
  }, [loadVehicles])

  const openHistory = useCallback(
    async (vehicle: Vehicle, highlightId: number | null = null) => {
      setSelected(vehicle)
      setHistoryLoading(true)
      setReport(null)
      setHistoryFilter(emptyMaintenanceFilter())
      setHighlightedMaintenanceId(highlightId)
      setMaintenanceFormOpen(false)
      setEditingMaintenance(null)
      try {
        // Maliyet özeti backend'de hesaplanıyor; geçmiş aynı yanıttan gelir.
        const result = await api.getVehicleReport(vehicle.id)
        setHistory(result.maintenances)
        setReport(result)
        setError('')
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Bakım geçmişi yüklenemedi.')
      } finally {
        setHistoryLoading(false)
      }
    },
    [],
  )

  useEffect(() => {
    if (focusVehicleId === null) return
    const target = vehicles.find((vehicle) => vehicle.id === focusVehicleId)
    if (target) {
      void openHistory(target, focusMaintenanceId)
      onFocusHandled()
    }
  }, [focusVehicleId, focusMaintenanceId, vehicles, openHistory, onFocusHandled])

  useEffect(() => {
    if (!startAddVehicle) return
    setEditing(null)
    setVehicleFormOpen(true)
    onFocusHandled()
  }, [startAddVehicle, onFocusHandled])

  const openVehicleForm = (vehicle: Vehicle | null) => {
    setEditing(vehicle)
    setVehicleFormOpen(true)
  }

  const saveVehicle = async (data: VehicleInput) => {
    if (editing) {
      await api.updateVehicle(editing.id, data)
    } else {
      await api.createVehicle(data)
    }
    setVehicleFormOpen(false)
    setEditing(null)
    await loadVehicles()
  }

  const saveMaintenance = async (data: MaintenanceInput) => {
    if (!selected) return
    if (editingMaintenance) {
      await api.updateMaintenance(selected.id, editingMaintenance.id, data)
    } else {
      await api.createMaintenance(selected.id, data)
    }
    setMaintenanceFormOpen(false)
    setEditingMaintenance(null)

    // Bakım kilometresi yükseldiyse backend araç kilometresini güncelledi.
    // Listeyi ve açık detayı taze verilerle yenile.
    try {
      const freshVehicles = await api.getVehicles()
      setVehicles(freshVehicles)
      const fresh =
        freshVehicles.find((vehicle) => vehicle.id === selected.id) ?? selected
      await openHistory(fresh)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Bakım geçmişi yenilenemedi.')
    }
  }

  const openMaintenanceForm = (record: Maintenance | null) => {
    setEditingMaintenance(record)
    setMaintenanceFormOpen(true)
  }

  const removeMaintenance = async (record: Maintenance) => {
    if (!selected) return
    const confirmed = window.confirm(
      `${record.type} bakım kaydını silmek istediğinizden emin misiniz?`,
    )
    if (!confirmed) return
    try {
      await api.deleteMaintenance(selected.id, record.id)
      await openHistory(selected)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Bakım kaydı silinemedi.')
    }
  }

  const removeVehicle = async (vehicle: Vehicle) => {
    if (!window.confirm(`${vehicle.plate} plakalı aracı silmek istediğinizden emin misiniz?`)) {
      return
    }
    try {
      await api.deleteVehicle(vehicle.id)
      if (selected?.id === vehicle.id) setSelected(null)
      await loadVehicles()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Araç silinemedi.')
    }
  }

  const updateHistoryFilter = (
    key: keyof MaintenanceFilter,
    value: string,
  ) => setHistoryFilter((current) => ({ ...current, [key]: value }))

  const exportReport = () => {
    if (!selected || !report) return
    setExporting(true)
    try {
      const pages = createVehicleReportPages(report, visibleHistory, filterDescription)
      downloadPdf(
        pages,
        `${selected.plate.replace(/\s+/g, '-')}-bakim-gecmisi.pdf`,
      )
      setError('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'PDF raporu oluşturulamadı.')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">Araçlar</h2>
          <p className="text-sm text-slate-500">
            Araçlarınızı ve bakım kayıtlarını yönetin
          </p>
        </div>
        <button
          type="button"
          onClick={() => openVehicleForm(null)}
          className="self-start rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
        >
          + Yeni Araç
        </button>
      </div>

      {error && (
        <div className="mt-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {loading ? (
        <p className="mt-6 text-sm text-slate-500">Yükleniyor...</p>
      ) : vehicles.length === 0 ? (
        <EmptyState
          hero
          title="İlk aracınızı ekleyin"
          description="Plaka, marka, model ve güncel kilometresiyle bir araç ekleyerek bakım takibine başlayın."
          actionLabel="+ Yeni Araç"
          onAction={() => openVehicleForm(null)}
        />
      ) : (
        <>
          <div className="mt-5 flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              id="vehicle-search"
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Plaka, marka veya model ara"
              aria-label="Araçlarda ara"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 sm:max-w-sm"
            />
            {hasVehicleFilters(search) && (
              <button
                type="button"
                onClick={() => setSearch('')}
                className="self-start rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
              >
                Aramayı temizle
              </button>
            )}
          </div>

          {hasVehicleFilters(search) && (
            <p className="mt-2 text-xs text-slate-500">
              {visibleVehicles.length} / {vehicles.length} araç gösteriliyor
            </p>
          )}

          {visibleVehicles.length === 0 ? (
            <EmptyState
              title="Eşleşen araç bulunamadı"
              description="Arama terimini değiştirmeyi veya filtreyi temizlemeyi deneyin."
              actionLabel="Aramayı temizle"
              onAction={() => setSearch('')}
            />
          ) : (
            <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {visibleVehicles.map((vehicle) => (
                <VehicleCard
                  key={vehicle.id}
                  vehicle={vehicle}
                  totalCost={costsByVehicle.get(vehicle.id)}
                  onViewHistory={() => void openHistory(vehicle)}
                  onEdit={() => openVehicleForm(vehicle)}
                  onDelete={() => void removeVehicle(vehicle)}
                />
              ))}
            </div>
          )}
        </>
      )}

      <VehicleForm
        open={vehicleFormOpen}
        initial={editing}
        onClose={() => setVehicleFormOpen(false)}
        onSubmit={saveVehicle}
      />

      {selected && (
        <Modal
          title={`${selected.plate} · Bakım Geçmişi`}
          onClose={() => {
            setSelected(null)
            setReport(null)
            setMaintenanceFormOpen(false)
            setEditingMaintenance(null)
          }}
        >
          <div className="mb-4 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">
            {selected.brand} {selected.model} · {selected.year} ·{' '}
            {formatNumber(selected.mileage)} km
          </div>

          {report && (
            <div className="mb-4 grid gap-2 rounded-xl border border-indigo-100 bg-indigo-50/50 p-3 sm:grid-cols-3">
              <div>
                <p className="text-xs text-slate-500">Toplam bakım gideri</p>
                <p className="text-lg font-semibold text-indigo-700">
                  {formatCurrency(report.total_cost)}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Bakım kaydı</p>
                <p className="text-lg font-semibold text-slate-900">
                  {formatNumber(report.maintenance_count)}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Ortalama maliyet</p>
                <p className="text-lg font-semibold text-slate-900">
                  {formatCurrency(report.average_cost)}
                </p>
              </div>
              {report.by_type.length > 0 && (
                <p className="text-xs text-slate-500 sm:col-span-3">
                  Türlere göre:{' '}
                  {report.by_type
                    .map((item) => `${item.type} ${formatCurrency(item.total_cost)}`)
                    .join(' · ')}
                </p>
              )}
            </div>
          )}

          <div className="mb-3 grid grid-cols-1 gap-2 rounded-xl bg-slate-50 p-3 sm:grid-cols-3">
            <div>
              <label htmlFor="history-type" className="text-xs font-medium text-slate-500">
                Bakım türü
              </label>
              <select
                id="history-type"
                value={historyFilter.type}
                onChange={(event) => updateHistoryFilter('type', event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm outline-none focus:border-indigo-500"
              >
                <option value="">Tüm türler</option>
                {historyTypes.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="history-from" className="text-xs font-medium text-slate-500">
                Başlangıç
              </label>
              <input
                id="history-from"
                type="date"
                value={historyFilter.from}
                onChange={(event) => updateHistoryFilter('from', event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm outline-none focus:border-indigo-500"
              />
            </div>
            <div>
              <label htmlFor="history-to" className="text-xs font-medium text-slate-500">
                Bitiş
              </label>
              <input
                id="history-to"
                type="date"
                value={historyFilter.to}
                onChange={(event) => updateHistoryFilter('to', event.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm outline-none focus:border-indigo-500"
              />
            </div>
          </div>

          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-slate-500">
              {visibleHistory.length} / {history.length} kayıt
            </span>
            <div className="flex items-center gap-3">
              {hasMaintenanceFilters(historyFilter) && (
                <button
                  type="button"
                  onClick={() => setHistoryFilter(emptyMaintenanceFilter())}
                  className="text-xs font-medium text-indigo-600 transition hover:underline"
                >
                  Filtreleri temizle
                </button>
              )}
              <button
                type="button"
                onClick={exportReport}
                disabled={!report || exporting}
                className="rounded-lg border border-indigo-200 px-3 py-2 text-sm font-medium text-indigo-700 transition hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {exporting ? 'PDF hazırlanıyor...' : 'PDF İndir'}
              </button>
              <button
                type="button"
                onClick={() => openMaintenanceForm(null)}
                className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
              >
                + Bakım Ekle
              </button>
            </div>
          </div>

          {historyLoading ? (
            <p className="py-6 text-center text-sm text-slate-500">Yükleniyor...</p>
          ) : (
            <MaintenanceList
              items={visibleHistory}
              highlightId={highlightedMaintenanceId}
              emptyText={
                hasMaintenanceFilters(historyFilter)
                  ? 'Filtreye uygun bakım kaydı yok.'
                  : 'Bu araç için henüz bakım kaydı yok.'
              }
              onEdit={openMaintenanceForm}
              onDelete={(item) => void removeMaintenance(item)}
            />
          )}
        </Modal>
      )}

      <MaintenanceForm
        open={maintenanceFormOpen}
        vehicle={selected}
        types={maintenanceTypes}
        initial={editingMaintenance}
        onClose={() => {
          setMaintenanceFormOpen(false)
          setEditingMaintenance(null)
        }}
        onSubmit={saveMaintenance}
      />
    </div>
  )
}
