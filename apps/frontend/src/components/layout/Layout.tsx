import { Outlet } from 'react-router-dom'
import { BottomNav } from './BottomNav'

export function Layout() {
  return (
    <div className="flex flex-col min-h-screen bg-tg-bg max-w-md mx-auto relative">
      <main className="flex-1 overflow-y-auto pb-20" style={{ paddingTop: 'var(--tg-content-top-padding)' }}>
        <Outlet />
      </main>
      <BottomNav />
    </div>
  )
}
