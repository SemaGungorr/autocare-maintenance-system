import type { Maintenance, Vehicle } from './types'

export interface MaintenanceFilter {
  type: string
  from: string
  to: string
}

export const emptyMaintenanceFilter = (): MaintenanceFilter => ({
  type: '',
  from: '',
  to: '',
})

// Türkçe karakterlere duyarlı, boşlukları yok sayan karşılaştırma.
// "34 abc 123" ile "34ABC123" aynı sonucu verir.
function normalize(value: string): string {
  // Türkçe `ı/I` ile Latin `i/I` aynı harf olarak aranır ("clıo" = "Clio").
  // NFD + aksan temizliği İ/ş/ğ/ü/ö/ç gibi karakterleri de duyarsız yapar.
  return value
    .toLocaleLowerCase('tr-TR')
    .replace(/ı/g, 'i')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/\s+/g, '')
}

export function filterVehicles(vehicles: Vehicle[], query: string): Vehicle[] {
  const needle = normalize(query.trim())
  if (!needle) return vehicles
  return vehicles.filter((vehicle) =>
    normalize(`${vehicle.plate} ${vehicle.brand} ${vehicle.model}`).includes(needle),
  )
}

export function filterMaintenances(
  items: Maintenance[],
  filter: MaintenanceFilter,
): Maintenance[] {
  return items.filter((item) => {
    if (filter.type && item.type !== filter.type) return false
    if (filter.from && item.date < filter.from) return false
    if (filter.to && item.date > filter.to) return false
    return true
  })
}

export function hasVehicleFilters(query: string): boolean {
  return query.trim().length > 0
}

export function hasMaintenanceFilters(filter: MaintenanceFilter): boolean {
  return Boolean(filter.type || filter.from || filter.to)
}
