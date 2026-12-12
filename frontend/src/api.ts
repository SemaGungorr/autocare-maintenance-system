import type {
  AuthResponse,
  AuthUser,
  CsrfResponse,
  Dashboard,
  Maintenance,
  MaintenanceInput,
  MonthlyCostReport,
  Paginated,
  Vehicle,
  VehicleCostSummary,
  VehicleInput,
  VehicleReport,
} from './types'

const BASE_URL = '/api'
const CSRF_HEADER = 'X-CSRF-Token'
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

const NETWORK_ERROR =
  'Sunucuya bağlanılamadı. Backend sunucusunun çalıştığından emin olun.'
const TIMEOUT_ERROR = 'İstek zaman aşımına uğradı. Lütfen tekrar deneyin.'
const INVALID_RESPONSE_ERROR = 'Sunucudan beklenmeyen bir yanıt alındı.'
const CSRF_ERROR = 'Oturum doğrulaması başarısız. Lütfen tekrar deneyin.'

const STATUS_MESSAGES: Record<number, string> = {
  401: 'Oturum süresi doldu. Lütfen tekrar giriş yapın.',
  403: 'Bu işlem için izniniz yok.',
  404: 'İstenen kayıt bulunamadı.',
  409: 'Bu kayıt zaten mevcut.',
  500: 'Sunucuda bir hata oluştu. Lütfen tekrar deneyin.',
}

let csrfToken = ''
let unauthorizedHandler: (() => void) | null = null

export function setCsrfToken(token: string): void {
  csrfToken = token
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

export async function ensureCsrfToken(): Promise<string> {
  if (csrfToken) return csrfToken
  let response: Response
  try {
    response = await fetch(`${BASE_URL}/auth/csrf`, { credentials: 'include' })
  } catch (error) {
    throw new Error(isAbortError(error) ? TIMEOUT_ERROR : NETWORK_ERROR)
  }
  if (!response.ok) throw new Error(CSRF_ERROR)
  let data: CsrfResponse
  try {
    data = (await response.json()) as CsrfResponse
  } catch {
    throw new Error(INVALID_RESPONSE_ERROR)
  }
  if (!data || typeof data.csrf_token !== 'string' || !data.csrf_token) {
    throw new Error(INVALID_RESPONSE_ERROR)
  }
  csrfToken = data.csrf_token
  return csrfToken
}

function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    error.name === 'AbortError'
  )
}

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const unsafe = !SAFE_METHODS.has(method.toUpperCase())
  if (unsafe && !csrfToken) await ensureCsrfToken()

  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (unsafe && csrfToken) headers[CSRF_HEADER] = csrfToken

  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers: Object.keys(headers).length > 0 ? headers : undefined,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: 'include',
    })
  } catch (error) {
    throw new Error(isAbortError(error) ? TIMEOUT_ERROR : NETWORK_ERROR)
  }

  if (!response.ok) {
    let detail: unknown
    try {
      detail = (await response.json()).detail
    } catch {
      detail = undefined
    }
    // Giriş/çıkış gibi auth çağrılarındaki 401, kullanıcı hatasıdır;
    // korumalı API çağrılarındaki 401 ise oturumu sonlandırır.
    if (response.status === 401 && !path.startsWith('/auth/')) {
      unauthorizedHandler?.()
    }
    throw new Error(toMessage(detail, response.status))
  }

  if (response.status === 204) return undefined as T
  try {
    return (await response.json()) as T
  } catch {
    throw new Error(INVALID_RESPONSE_ERROR)
  }
}

function toMessage(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === 'object' && item !== null) {
          const field =
            'field' in item ? String((item as { field?: unknown }).field ?? '') : ''
          const message =
            'message' in item
              ? String((item as { message?: unknown }).message ?? 'Geçersiz değer')
              : 'Geçersiz değer'
          return field ? `${field}: ${message}` : message
        }
        return String(item)
      })
      .join(', ')
  }
  return STATUS_MESSAGES[status] ?? `İstek başarısız oldu (${status}).`
}

async function authRequest(
  path: string,
  email: string,
  password: string,
): Promise<AuthResponse> {
  const result = await request<AuthResponse>(path, 'POST', { email, password })
  csrfToken = result.csrf_token
  return result
}

export const api = {
  getCsrfToken: ensureCsrfToken,
  login: (email: string, password: string) => authRequest('/auth/login', email, password),
  register: (email: string, password: string) =>
    authRequest('/auth/register', email, password),
  logout: async () => {
    await request<void>('/auth/logout', 'POST')
    csrfToken = ''
  },
  me: () => request<AuthUser>('/auth/me'),
  getVehicles: () => request<Vehicle[]>('/vehicles'),
  // Ekranlar mevcut dizi sözleşmesini kullanmaya devam eder; sayfalama isteğe bağlıdır.
  getVehiclesPage: (page = 1, pageSize = 20) =>
    request<Paginated<Vehicle>>(
      `/vehicles?page=${encodeURIComponent(page)}&page_size=${encodeURIComponent(pageSize)}`,
    ),
  createVehicle: (data: VehicleInput) =>
    request<Vehicle>('/vehicles', 'POST', data),
  updateVehicle: (id: number, data: VehicleInput) =>
    request<Vehicle>(`/vehicles/${id}`, 'PUT', data),
  deleteVehicle: (id: number) => request<void>(`/vehicles/${id}`, 'DELETE'),
  getMaintenances: (vehicleId: number) =>
    request<Maintenance[]>(`/vehicles/${vehicleId}/maintenances`),
  getMaintenancesPage: (vehicleId: number, page = 1, pageSize = 20) =>
    request<Paginated<Maintenance>>(
      `/vehicles/${vehicleId}/maintenances?page=${encodeURIComponent(page)}` +
        `&page_size=${encodeURIComponent(pageSize)}`,
    ),
  createMaintenance: (vehicleId: number, data: MaintenanceInput) =>
    request<Maintenance>(`/vehicles/${vehicleId}/maintenances`, 'POST', data),
  updateMaintenance: (
    vehicleId: number,
    maintenanceId: number,
    data: MaintenanceInput,
  ) =>
    request<Maintenance>(
      `/vehicles/${vehicleId}/maintenances/${maintenanceId}`,
      'PUT',
      data,
    ),
  deleteMaintenance: (vehicleId: number, maintenanceId: number) =>
    request<void>(`/vehicles/${vehicleId}/maintenances/${maintenanceId}`, 'DELETE'),
  getDashboard: () => request<Dashboard>('/dashboard'),
  getMaintenanceTypes: () => request<string[]>('/meta/maintenance-types'),
  getVehicleCosts: () => request<VehicleCostSummary[]>('/reports/vehicle-costs'),
  getMonthlyCosts: () => request<MonthlyCostReport>('/reports/monthly-costs'),
  getVehicleReport: (vehicleId: number) =>
    request<VehicleReport>(`/vehicles/${vehicleId}/report`),
}
