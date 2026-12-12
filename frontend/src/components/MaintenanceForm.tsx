import { useEffect, useState, type FormEvent } from 'react'
import { todayInputValue } from '../format'
import type { Maintenance, MaintenanceInput, Vehicle } from '../types'
import { Modal } from './Modal'

interface MaintenanceFormProps {
  open: boolean
  vehicle: Vehicle | null
  types: string[]
  initial?: Maintenance | null
  onClose: () => void
  onSubmit: (data: MaintenanceInput) => Promise<void>
}

const blankForm = (vehicle: Vehicle | null, types: string[]): MaintenanceInput => ({
  type: types[0] ?? '',
  date: todayInputValue(),
  mileage: vehicle?.mileage ?? 0,
  cost: 0,
})

const formFromRecord = (
  record: Maintenance | null,
  vehicle: Vehicle | null,
  types: string[],
): MaintenanceInput =>
  record
    ? {
        type: record.type,
        date: record.date,
        mileage: record.mileage,
        cost: record.cost,
      }
    : blankForm(vehicle, types)

const labelClass = 'block text-sm font-medium text-slate-700'
const inputClass =
  'mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'

export function MaintenanceForm({
  open,
  vehicle,
  types,
  initial,
  onClose,
  onSubmit,
}: MaintenanceFormProps) {
  const [form, setForm] = useState<MaintenanceInput>(blankForm(null, types))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    setError('')
    setForm(formFromRecord(initial ?? null, vehicle, types))
  }, [open, initial, vehicle, types])

  if (!open) return null

  // Eski kayıtlarda listeye olmayan bir tür varsa düzenlemede kaybolmasın.
  const options =
    initial && form.type && !types.includes(form.type)
      ? [form.type, ...types]
      : types

  const update = <K extends keyof MaintenanceInput>(
    key: K,
    value: MaintenanceInput[K],
  ) => setForm((current) => ({ ...current, [key]: value }))

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')
    setSaving(true)
    try {
      await onSubmit({
        type: form.type,
        date: form.date,
        mileage: Number(form.mileage),
        cost: Number(form.cost),
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Bakım kaydı eklenemedi.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      title={initial ? 'Bakım kaydını düzenle' : `${vehicle?.plate ?? ''} için bakım ekle`}
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className={labelClass} htmlFor="maintenance-type">
            Bakım türü
          </label>
          <select
            id="maintenance-type"
            className={inputClass}
            value={form.type}
            onChange={(event) => update('type', event.target.value)}
            required
          >
            {options.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className={labelClass} htmlFor="maintenance-date">
              Tarih
            </label>
            <input
              id="maintenance-date"
              type="date"
              className={inputClass}
              value={form.date}
              onChange={(event) => update('date', event.target.value)}
              required
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="maintenance-mileage">
              Kilometre
            </label>
            <input
              id="maintenance-mileage"
              type="number"
              className={inputClass}
              value={form.mileage}
              onChange={(event) => update('mileage', Number(event.target.value))}
              required
              min={0}
            />
          </div>
        </div>
        <div>
          <label className={labelClass} htmlFor="maintenance-cost">
            Maliyet (₺)
          </label>
          <input
            id="maintenance-cost"
            type="number"
            step="0.01"
            className={inputClass}
            value={form.cost}
            onChange={(event) => update('cost', Number(event.target.value))}
            required
            min={0}
          />
        </div>
        {error && (
          <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
          >
            İptal
          </button>
          <button
            type="submit"
            disabled={saving || !form.type}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {saving ? 'Kaydediliyor...' : initial ? 'Güncelle' : 'Kaydet'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
