const numberFormatter = new Intl.NumberFormat('tr-TR')

const currencyFormatter = new Intl.NumberFormat('tr-TR', {
  style: 'currency',
  currency: 'TRY',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const dateFormatter = new Intl.DateTimeFormat('tr-TR', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
})

export const formatNumber = (value: number): string => numberFormatter.format(value)

export const formatCurrency = (value: number): string => currencyFormatter.format(value)

export const formatDate = (value: string): string =>
  dateFormatter.format(new Date(`${value}T00:00:00`))

const turkishMonths = [
  'Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran',
  'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık',
]

// "2026-11" -> "Kas 26" (grafik) / "Kasım 2026" (rapor) biçiminde etiket.
export function monthLabel(value: string, compact = true): string {
  const [year, month] = value.split('-').map(Number)
  const name = turkishMonths[month - 1] ?? value
  const label = compact ? name.slice(0, 3) : name
  const labelYear = compact ? String(year).slice(-2) : String(year)
  return `${label} ${labelYear}`
}

export const todayInputValue = (): string =>
  new Date(Date.now() - new Date().getTimezoneOffset() * 60_000)
    .toISOString()
    .slice(0, 10)
