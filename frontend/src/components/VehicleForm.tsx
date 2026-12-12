import { useEffect, useState, type FormEvent } from 'react'
import type { Vehicle, VehicleInput } from '../types'
import { Modal } from './Modal'

interface VehicleFormProps {
  open: boolean
  initial?: Vehicle | null
  onClose: () => void
  onSubmit: (data: VehicleInput) => Promise<void>
}

interface FormState {
  plate: string
  brand: string
  model: string
  year: string
  mileage: string
}

const blankForm = (): FormState => ({
  plate: '',
  brand: '',
  model: '',
  year: String(new Date().getFullYear()),
  mileage: '0',
})

const labelClass = 'block text-sm font-medium text-slate-700'
const inputClass =
  'mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100'

export function VehicleForm({ open, initial, onClose, onSubmit }: VehicleFormProps) {
  const [form, setForm] = useState<FormState>(blankForm)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    setError('')
    setForm(
      initial
        ? {
            plate: initial.plate,
            brand: initial.brand,
            model: initial.model,
            year: String(initial.year),
            mileage: String(initial.mileage),
          }
        : blankForm(),
    )
  }, [open, initial])

  if (!open) return null

  const update = (key: keyof FormState, value: string) =>
    setForm((current) => ({ ...current, [key]: value }))

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')
    setSaving(true)
    try {
      await onSubmit({
        plate: form.plate.trim(),
        brand: form.brand.trim(),
        model: form.model.trim(),
        year: Number(form.year),
        mileage: Number(form.mileage),
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Araç kaydedilemedi.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal title={initial ? 'Aracı düzenle' : 'Yeni araç ekle'} onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className={labelClass} htmlFor="plate">
            Plaka
          </label>
          <input
            id="plate"
            className={inputClass}
            value={form.plate}
            onChange={(event) => update('plate', event.target.value)}
            required
            maxLength={20}
            placeholder="34 ABC 123"
          />
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className={labelClass} htmlFor="brand">
              Marka
            </label>
            <input
              id="brand"
              className={inputClass}
              value={form.brand}
              onChange={(event) => update('brand', event.target.value)}
              required
              maxLength={60}
              placeholder="Toyota"
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="model">
              Model
            </label>
            <input
              id="model"
              className={inputClass}
              value={form.model}
              onChange={(event) => update('model', event.target.value)}
              required
              maxLength={60}
              placeholder="Corolla"
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="year">
              Yıl
            </label>
            <input
              id="year"
              type="number"
              className={inputClass}
              value={form.year}
              onChange={(event) => update('year', event.target.value)}
              required
              min={1900}
              max={2100}
            />
          </div>
          <div>
            <label className={labelClass} htmlFor="mileage">
              Kilometre
            </label>
            <input
              id="mileage"
              type="number"
              className={inputClass}
              value={form.mileage}
              onChange={(event) => update('mileage', event.target.value)}
              required
              min={0}
            />
          </div>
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
            disabled={saving}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {saving ? 'Kaydediliyor...' : 'Kaydet'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
