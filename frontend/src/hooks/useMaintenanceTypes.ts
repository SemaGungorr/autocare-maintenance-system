import { useEffect, useState } from 'react'
import { api } from '../api'

// Bakım türleri backend'deki tek kaynaktan (config.SERVICE_INTERVALS) gelir.
// Sayfalar arası geçişte tekrar istek atmamak için sonuç önbelleğe alınır.
let cachedTypes: string[] | null = null

export function useMaintenanceTypes(): string[] {
  const [types, setTypes] = useState<string[]>(cachedTypes ?? [])

  useEffect(() => {
    if (cachedTypes) {
      setTypes(cachedTypes)
      return
    }
    let active = true
    api
      .getMaintenanceTypes()
      .then((result) => {
        if (result.length === 0) return
        cachedTypes = result
        if (active) setTypes(result)
      })
      .catch(() => {
        // Hata, diğer API çağrılarının hata gösteriminde zaten görünür.
      })
    return () => {
      active = false
    }
  }, [])

  return types
}
