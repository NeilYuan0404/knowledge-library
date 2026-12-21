import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"

import { TopBar } from "@/components/TopBar/TopBar"
import { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

function Layout() {
  return (
    <div className="min-h-svh">
      <TopBar />
      <main className="mx-auto max-w-7xl px-4 py-6 md:p-8">
        <Outlet />
      </main>
    </div>
  )
}
