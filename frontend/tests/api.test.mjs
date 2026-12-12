import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'

import { api } from '../src/api.ts'

const originalFetch = globalThis.fetch

function jsonResponse(data, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => data }
}

function brokenResponse(status) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => {
      throw new SyntaxError('invalid json')
    },
  }
}

afterEach(() => {
  globalThis.fetch = originalFetch
})

test('ağ hatası kullanıcı dostu Türkçe mesaja dönüşür', async () => {
  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch')
  }
  await assert.rejects(api.getVehicles(), /Sunucuya bağlanılamadı/)
})

test('iptal edilen istek zaman aşımı mesajı verir', async () => {
  globalThis.fetch = async () => {
    const error = new Error('aborted')
    error.name = 'AbortError'
    throw error
  }
  await assert.rejects(api.getVehicles(), /zaman aşımına uğradı/)
})

test('backend hata mesajı korunur', async () => {
  globalThis.fetch = async () => jsonResponse({ detail: 'Araç bulunamadı.' }, 404)
  await assert.rejects(api.getVehicles(), /Araç bulunamadı/)
})

test('detay dönmeyen 500 hatası için Türkçe varsayılan mesaj', async () => {
  globalThis.fetch = async () => brokenResponse(500)
  await assert.rejects(api.getVehicles(), /Sunucuda bir hata oluştu/)
})

test('bozuk başarılı yanıt Türkçe mesaj verir', async () => {
  globalThis.fetch = async () => brokenResponse(200)
  await assert.rejects(api.getDashboard(), /beklenmeyen bir yanıt/)
})

test('bakım türleri tek kaynak endpointinden okunur', async () => {
  let requestedUrl = ''
  globalThis.fetch = async (url) => {
    requestedUrl = url
    return jsonResponse(['Yağ Değişimi', 'Fren Bakımı'])
  }

  const types = await api.getMaintenanceTypes()

  assert.deepEqual(types, ['Yağ Değişimi', 'Fren Bakımı'])
  assert.equal(requestedUrl, '/api/meta/maintenance-types')
})

test('mevcut liste çağrıları sorgu parametresi göndermez ve dizi bekler', async () => {
  const requested = []
  globalThis.fetch = async (url) => {
    requested.push(url)
    return jsonResponse([{ id: 1, plate: '34 SK 098' }])
  }

  const vehicles = await api.getVehicles()
  const maintenances = await api.getMaintenances(1)

  assert.deepEqual(vehicles, [{ id: 1, plate: '34 SK 098' }])
  assert.deepEqual(maintenances, [{ id: 1, plate: '34 SK 098' }])
  assert.deepEqual(requested, [
    '/api/vehicles',
    '/api/vehicles/1/maintenances',
  ])
})

test('sayfalama isteği parametreleri iletir ve envelope döndürür', async () => {
  let requestedUrl = ''
  const envelope = {
    items: [{ id: 7 }],
    total: 11,
    page: 2,
    page_size: 10,
    pages: 2,
  }
  globalThis.fetch = async (url) => {
    requestedUrl = url
    return jsonResponse(envelope)
  }

  const result = await api.getVehiclesPage(2, 10)

  assert.equal(requestedUrl, '/api/vehicles?page=2&page_size=10')
  assert.deepEqual(result, envelope)
})

test('bakım sayfalama isteği doğru URL’yi kullanır', async () => {
  let requestedUrl = ''
  globalThis.fetch = async (url) => {
    requestedUrl = url
    return jsonResponse({ items: [], total: 0, page: 1, page_size: 5, pages: 0 })
  }

  const result = await api.getMaintenancesPage(42, 1, 5)

  assert.equal(
    requestedUrl,
    '/api/vehicles/42/maintenances?page=1&page_size=5',
  )
  assert.equal(result.total, 0)
})
