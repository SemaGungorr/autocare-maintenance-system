import { useState } from 'react'
import { AuthProvider, useAuth } from './auth/AuthContext'
import { Layout, type Page } from './components/Layout'
import { Dashboard } from './pages/Dashboard'
import { Login } from './pages/Login'
import { Vehicles } from './pages/Vehicles'

function AuthenticatedApp() {
  const { user, loading, logout } = useAuth()
  const [page, setPage] = useState<Page>('dashboard')
  const [focusVehicleId, setFocusVehicleId] = useState<number | null>(null)
  const [focusMaintenanceId, setFocusMaintenanceId] = useState<number | null>(null)
  const [startAddVehicle, setStartAddVehicle] = useState(false)

  const clearIntent = () => {
    setFocusVehicleId(null)
    setFocusMaintenanceId(null)
    setStartAddVehicle(false)
  }

  const navigate = (next: Page) => {
    clearIntent()
    setPage(next)
  }

  const openVehicleHistory = (vehicleId: number, maintenanceId: number) => {
    clearIntent()
    setFocusVehicleId(vehicleId)
    setFocusMaintenanceId(maintenanceId)
    setPage('vehicles')
  }

  const addVehicle = () => {
    clearIntent()
    setStartAddVehicle(true)
    setPage('vehicles')
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-100 text-sm text-slate-500">
        Yükleniyor...
      </div>
    )
  }

  if (!user) return <Login />

  return (
    <Layout
      page={page}
      onNavigate={navigate}
      userEmail={user.email}
      onLogout={() => void logout()}
    >
      {page === 'dashboard' ? (
        <Dashboard onOpenVehicle={openVehicleHistory} onAddVehicle={addVehicle} />
      ) : (
        <Vehicles
          focusVehicleId={focusVehicleId}
          focusMaintenanceId={focusMaintenanceId}
          startAddVehicle={startAddVehicle}
          onFocusHandled={clearIntent}
        />
      )}
    </Layout>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <AuthenticatedApp />
    </AuthProvider>
  )
}
