import assert from 'node:assert/strict'
import { test } from 'node:test'

import {
  emptyMaintenanceFilter,
  filterMaintenances,
  filterVehicles,
  hasMaintenanceFilters,
  hasVehicleFilters,
} from '../src/filters.ts'

const vehicles = [
  {
    id: 1,
    plate: '34 ABC 123',
    brand: 'Toyota',
    model: 'Corolla',
    year: 2019,
    mileage: 100000,
    created_at: '2026-01-01T00:00:00',
  },
  {
    id: 2,
    plate: '06 XYZ 999',
    brand: 'Renault',
    model: 'Clio',
    year: 2021,
    mileage: 40000,
    created_at: '2026-01-02T00:00:00',
  },
]

const maintenances = [
  { id: 1, vehicle_id: 1, type: 'Yağ Değişimi', date: '2026-01-05', mileage: 10000, cost: 1000 },
  { id: 2, vehicle_id: 1, type: 'Fren Bakımı', date: '2026-03-10', mileage: 20000, cost: 2000 },
  { id: 3, vehicle_id: 1, type: 'Yağ Değişimi', date: '2026-06-20', mileage: 30000, cost: 1500 },
]

test('boş araç araması tüm araçları döndürür', () => {
  assert.equal(filterVehicles(vehicles, '   '), vehicles)
})

test('plaka araması büyük/küçük harf ve boşlukları yok sayar', () => {
  assert.deepEqual(
    filterVehicles(vehicles, '34abc123').map((item) => item.id),
    [1],
  )
  assert.deepEqual(
    filterVehicles(vehicles, '06 xyz').map((item) => item.id),
    [2],
  )
})

test('marka ve model alanlarında arama yapılabilir', () => {
  assert.deepEqual(filterVehicles(vehicles, 'toyota').map((item) => item.id), [1])
  assert.deepEqual(filterVehicles(vehicles, 'clıo').map((item) => item.id), [2])
  assert.deepEqual(filterVehicles(vehicles, 'corolla').map((item) => item.id), [1])
})

test('Türkçe karakterler ve aksanlar aramada duyarsızdır', () => {
  const local = [{ ...vehicles[0], brand: 'İstanbul', model: 'Öz Şahin' }]
  assert.deepEqual(filterVehicles(local, 'istanbul').map((item) => item.id), [1])
  assert.deepEqual(filterVehicles(local, 'oz sahin').map((item) => item.id), [1])
  assert.deepEqual(filterVehicles(local, 'İSTANBUL').map((item) => item.id), [1])
})

test('eşleşmeyen araç araması boş liste döndürür', () => {
  assert.deepEqual(filterVehicles(vehicles, 'bmw'), [])
})

test('bakım türü filtresi uygulanır', () => {
  assert.deepEqual(
    filterMaintenances(maintenances, { ...emptyMaintenanceFilter(), type: 'Yağ Değişimi' }).map(
      (item) => item.id,
    ),
    [1, 3],
  )
})

test('tarih aralığı dahili olarak uygulanır', () => {
  assert.deepEqual(
    filterMaintenances(maintenances, {
      ...emptyMaintenanceFilter(),
      from: '2026-01-05',
      to: '2026-03-10',
    }).map((item) => item.id),
    [1, 2],
  )
})

test('tür ve tarih filtreleri birlikte uygulanır', () => {
  assert.deepEqual(
    filterMaintenances(maintenances, {
      type: 'Yağ Değişimi',
      from: '2026-02-01',
      to: '2026-12-31',
    }).map((item) => item.id),
    [3],
  )
})

test('boş filtre tüm bakımları döndürür', () => {
  assert.deepEqual(filterMaintenances(maintenances, emptyMaintenanceFilter()), maintenances)
})

test('filtre aktiflik yardımcıları doğru çalışır', () => {
  assert.equal(hasVehicleFilters('  '), false)
  assert.equal(hasVehicleFilters(' 34 ABC '), true)
  assert.equal(hasMaintenanceFilters(emptyMaintenanceFilter()), false)
  assert.equal(hasMaintenanceFilters({ type: '', from: '2026-01-01', to: '' }), true)
})
