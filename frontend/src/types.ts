export interface AuthUser {
  id: number
  email: string
  created_at: string
}

export interface AuthResponse {
  user: AuthUser
  csrf_token: string
}

export interface CsrfResponse {
  csrf_token: string
}

export interface Vehicle {
  id: number
  plate: string
  brand: string
  model: string
  year: number
  mileage: number
  created_at: string
}

export interface VehicleInput {
  plate: string
  brand: string
  model: string
  year: number
  mileage: number
}

// İsteğe bağlı sayfalama yanıtı; parametresiz listeler dizi döner.
export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface Maintenance {
  id: number
  vehicle_id: number
  type: string
  date: string
  mileage: number
  cost: number
}

export interface MaintenanceInput {
  type: string
  date: string
  mileage: number
  cost: number
}

export type DueStatus = 'overdue' | 'upcoming'

export interface DueMaintenance {
  maintenance_id: number
  vehicle_id: number
  plate: string
  vehicle_name: string
  type: string
  last_date: string
  last_mileage: number
  current_mileage: number
  status: DueStatus
  reason: string
}

export interface Dashboard {
  total_vehicles: number
  total_maintenances: number
  total_cost: number
  no_history: number
  overdue: DueMaintenance[]
  upcoming: DueMaintenance[]
}

export interface VehicleCostSummary {
  vehicle_id: number
  plate: string
  total_cost: number
  maintenance_count: number
}

export interface MonthlyCost {
  month: string
  total_cost: number
  maintenance_count: number
}

export interface MonthlyCostReport {
  months: MonthlyCost[]
  total_cost: number
  maintenance_count: number
}

export interface CostByType {
  type: string
  total_cost: number
  maintenance_count: number
}

export interface VehicleReport {
  vehicle: Vehicle
  total_cost: number
  maintenance_count: number
  average_cost: number
  by_type: CostByType[]
  maintenances: Maintenance[]
}
