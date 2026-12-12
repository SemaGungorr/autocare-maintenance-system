import assert from 'node:assert/strict'
import { afterEach, beforeEach, test } from 'node:test'

import { api, setCsrfToken, setUnauthorizedHandler } from '../src/api.ts'

const originalFetch = globalThis.fetch

function jsonResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => data,
  }
}

beforeEach(() => {
  setCsrfToken('')
  setUnauthorizedHandler(null)
})

afterEach(() => {
  globalThis.fetch = originalFetch
  setCsrfToken('')
  setUnauthorizedHandler(null)
})

test('giriş isteği cookie ve CSRF header gönderir', async () => {
  let captured = null
  globalThis.fetch = async (url, options) => {
    captured = { url, options }
    return jsonResponse({
      user: { id: 1, email: 'test@autocare.local', created_at: '2026-11-21' },
      csrf_token: 'yeni-csrf',
    })
  }

  setCsrfToken('eski-csrf')
  const result = await api.login('test@autocare.local', 'GuvenliParola123!')

  assert.equal(result.user.email, 'test@autocare.local')
  assert.equal(captured.url, '/api/auth/login')
  assert.equal(captured.options.credentials, 'include')
  assert.equal(captured.options.headers['X-CSRF-Token'], 'eski-csrf')
  assert.deepEqual(JSON.parse(captured.options.body), {
    email: 'test@autocare.local',
    password: 'GuvenliParola123!',
  })

  // Giriş yanıtındaki yeni token sonraki isteklerde kullanılır.
  await api.createVehicle({
    plate: '34 ABC 123',
    brand: 'Toyota',
    model: 'Corolla',
    year: 2020,
    mileage: 1000,
  })
  assert.equal(captured.options.headers['X-CSRF-Token'], 'yeni-csrf')
})

test('CSRF token otomatik alınır ve state-changing istekte kullanılır', async () => {
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    if (url === '/api/auth/csrf') return jsonResponse({ csrf_token: 'csrf-xyz' })
    return jsonResponse([])
  }

  await api.getVehicles()
  assert.equal(calls[0].url, '/api/vehicles')
  assert.equal(calls[0].options.headers, undefined)

  await api.deleteVehicle(7)
  assert.equal(calls[1].url, '/api/auth/csrf')
  assert.equal(calls[1].options.credentials, 'include')
  assert.equal(calls[2].url, '/api/vehicles/7')
  assert.equal(calls[2].options.method, 'DELETE')
  assert.equal(calls[2].options.headers['X-CSRF-Token'], 'csrf-xyz')
})

test('korumalı API 401 yanıtı oturum kapatma handlerını tetikler', async () => {
  let triggered = 0
  setUnauthorizedHandler(() => {
    triggered += 1
  })
  setCsrfToken('csrf-token')
  globalThis.fetch = async () =>
    jsonResponse({ detail: 'Oturum açmanız gerekiyor.' }, 401)

  await assert.rejects(api.getVehicles(), /Oturum açmanız gerekiyor/)
  assert.equal(triggered, 1)
})

test('girişteki 401 kullanıcı hatasıdır ve oturum handlerını tetiklemez', async () => {
  let triggered = 0
  setUnauthorizedHandler(() => {
    triggered += 1
  })
  setCsrfToken('csrf-token')
  globalThis.fetch = async () =>
    jsonResponse({ detail: 'E-posta veya parola hatalı.' }, 401)

  await assert.rejects(
    api.login('test@autocare.local', 'YanlisParola123!'),
    /E-posta veya parola hatalı/,
  )
  assert.equal(triggered, 0)
})

test('çıkış başarılı olduğunda CSRF token temizlenir', async () => {
  setCsrfToken('csrf-token')
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    if (url === '/api/auth/csrf') return jsonResponse({ csrf_token: 'csrf-token' })
    return jsonResponse({ detail: 'Oturum kapatıldı.' })
  }

  await api.logout()
  await api.createVehicle({
    plate: '34 ABC 123',
    brand: 'Toyota',
    model: 'Corolla',
    year: 2020,
    mileage: 1000,
  })

  assert.equal(calls[0].url, '/api/auth/logout')
  assert.equal(calls[0].options.headers['X-CSRF-Token'], 'csrf-token')
  assert.equal(calls[1].url, '/api/auth/csrf')
  assert.equal(calls[2].options.headers['X-CSRF-Token'], 'csrf-token')
})
