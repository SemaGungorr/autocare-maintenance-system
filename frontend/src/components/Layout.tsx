import type { ReactNode } from 'react'

export type Page = 'dashboard' | 'vehicles'

interface LayoutProps {
  page: Page
  onNavigate: (page: Page) => void
  children: ReactNode
  userEmail?: string
  onLogout?: () => void
}

const navigation: { key: Page; label: string }[] = [
  { key: 'dashboard', label: 'Panel' },
  { key: 'vehicles', label: 'Araçlar' },
]

export function Layout({
  page,
  onNavigate,
  children,
  userEmail,
  onLogout,
}: LayoutProps) {
  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <header className="bg-slate-900 text-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-500 text-lg font-bold">
              A
            </span>
            <div>
              <h1 className="text-xl font-semibold leading-tight tracking-tight">
                AutoCare
              </h1>
              <p className="text-xs text-slate-400">Araç bakım takip sistemi</p>
            </div>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <nav className="flex gap-2">
              {navigation.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => onNavigate(item.key)}
                  className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
                    page === item.key
                      ? 'bg-indigo-500 text-white'
                      : 'text-slate-300 hover:bg-white/10 hover:text-white'
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </nav>
            {userEmail && (
              <div className="flex items-center gap-3 border-slate-700 sm:border-l sm:pl-3">
                <span className="max-w-[180px] truncate text-xs text-slate-300">
                  {userEmail}
                </span>
                <button
                  type="button"
                  onClick={onLogout}
                  className="rounded-lg px-3 py-2 text-sm font-medium text-slate-300 transition hover:bg-white/10 hover:text-white"
                >
                  Çıkış
                </button>
              </div>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
    </div>
  )
}
